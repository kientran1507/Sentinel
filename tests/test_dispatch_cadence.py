"""Durable, explicit destination pacing; every sender is an in-memory fixture."""
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from datetime import timedelta
from pathlib import Path
from threading import Barrier
from unittest.mock import Mock, patch

from services.alerting.dispatch import OutboxDispatcher, RetryableSendError
from services.alerting.outbox import DispatchCadence
from services.commands.handler import CommandHandler
from services.discovery.device_registry import DeviceRegistry
from services.storage import OutboxConflictError, OutboxRepository, SQLiteStorage
from services.storage.base import StorageInitializationError
from tests.test_outbox_models import NOW, snapshot


class DispatchCadenceContract:
    def cadence_repository(self, storage=None):
        return OutboxRepository(storage or self.storage)

    def cadence_job(self, key='first', repository=None, **changes):
        return (repository or self.cadence_repository()).enqueue(**(dict(network_scope='lab', destination='telegram-ops-v1',
            provider='telegram', snapshot=snapshot(alert_id=key), created_at=NOW) | changes))

    def configure_cadence(self, repository=None, **changes):
        return (repository or self.cadence_repository()).configure_cadence(**(dict(network_scope='lab', destination='telegram-ops-v1',
            provider='telegram', policy=DispatchCadence(), now=NOW) | changes))

    def cadence_rows(self):
        with self.storage.transaction() as connection:
            return {table: [dict(row) for row in connection.execute('SELECT * FROM ' + table + order).fetchall()]
                for table, order in (('notification_outbox', ' ORDER BY job_id'), ('notification_outbox_attempts', ' ORDER BY job_id, attempt_no'),
                                    ('notification_deliveries', ' ORDER BY attempt_id'), ('notification_dispatch_cadence', ' ORDER BY network_scope, destination'))}

    def cadence_dispatcher(self, provider, clock=None, repository=None):
        return OutboxDispatcher(repository or self.cadence_repository(), network_scope='lab',
            destinations={'telegram-ops-v1': provider}, clock=clock or (lambda: NOW))

    def test_cadence_backlog_batch_sends_only_one_per_exact_interval_without_sql_over_send(self):
        jobs = [self.cadence_job(str(index)) for index in range(3)]
        self.configure_cadence()
        now = [NOW]; sent = []
        reader = self.cadence_repository(self.independent_storage())
        provider = Mock(); provider.name = 'telegram'
        def send(alert):
            state = reader.get_cadence(network_scope='lab', destination='telegram-ops-v1')
            self.assertEqual(state['last_started_at'], now[0].isoformat())
            # This independent writer would block if the sender still held SQL locks.
            other = next(job for job in jobs if job.snapshot.alert_id != alert.alert_id)
            self.assertIsNone(reader.claim(other.job_id, network_scope='lab', now=now[0] + timedelta(seconds=10)))
            sent.append((alert.alert_id, now[0]))
        provider.send.side_effect = send
        dispatcher = self.cadence_dispatcher(provider, clock=lambda: now[0])
        for second in (0, 9.999999, 10, 19.999999, 20):
            now[0] = NOW + timedelta(seconds=second)
            dispatcher.dispatch_due(limit=10)
        self.assertEqual([value[1] for value in sent], [NOW, NOW + timedelta(seconds=10), NOW + timedelta(seconds=20)])
        self.assertEqual(len({value[0] for value in sent}), 3)
        self.assertEqual([row['attempt_count'] for row in self.cadence_rows()['notification_outbox']], [1, 1, 1])

    def test_cadence_active_claim_blocks_next_job_until_completion_or_explicit_expiry(self):
        repo = self.cadence_repository(); first = self.cadence_job(); second = self.cadence_job('second'); self.configure_cadence()
        claimed = repo.claim(first.job_id, network_scope='lab', now=NOW)
        before = self.cadence_rows()
        self.assertIsNone(repo.claim(second.job_id, network_scope='lab', now=NOW + timedelta(seconds=10)))
        self.assertEqual(self.cadence_rows(), before)
        repo.expire_claims(network_scope='lab', now=NOW + timedelta(seconds=60))
        self.assertEqual(repo.get(first.job_id, network_scope='lab').status.value, 'uncertain')
        self.assertIsNotNone(repo.claim(second.job_id, network_scope='lab', now=NOW + timedelta(seconds=60)))
        self.assertIsNone(repo.claim(first.job_id, network_scope='lab', now=NOW + timedelta(seconds=120)))

    def test_cadence_retry_respects_both_job_delay_and_destination_gap(self):
        job = self.cadence_job(); self.configure_cadence(policy=DispatchCadence(60))
        repo = self.cadence_repository(); now = [NOW]
        provider = Mock(); provider.name = 'telegram'; provider.send.side_effect = RetryableSendError('fixture nonacceptance')
        dispatcher = self.cadence_dispatcher(provider, clock=lambda: now[0])
        self.assertEqual(dispatcher.dispatch_one(job.job_id).job.status.value, 'retry_wait')
        now[0] += timedelta(seconds=30)
        self.assertFalse(dispatcher.dispatch_one(job.job_id).attempted)
        self.assertEqual(repo.get(job.job_id, network_scope='lab').attempt_count, 1)
        now[0] += timedelta(seconds=30); provider.send.side_effect = None
        self.assertEqual(dispatcher.dispatch_one(job.job_id).job.status.value, 'sent')
        self.assertEqual(provider.send.call_count, 2)

    def test_cadence_scopes_and_destination_labels_have_independent_slots(self):
        repo = self.cadence_repository()
        for scope, label in (('lab', 'telegram-ops-v1'), ('other', 'telegram-ops-v1'), ('lab', 'telegram-other-v1')):
            job = self.cadence_job(scope + label, network_scope=scope, destination=label)
            self.configure_cadence(network_scope=scope, destination=label)
            self.assertIsNotNone(repo.claim(job.job_id, network_scope=scope, now=NOW))
        self.assertIsNone(repo.get_cadence(network_scope='missing', destination='telegram-ops-v1'))

    def test_cadence_parallel_different_jobs_share_one_slot_across_independent_writers(self):
        jobs = [self.cadence_job('race-' + str(index)) for index in range(2)]; self.configure_cadence()
        repositories = [self.cadence_repository(), self.cadence_repository(self.independent_storage())]; barrier = Barrier(2)
        def claim(index):
            barrier.wait(timeout=5)
            return repositories[index].claim(jobs[index].job_id, network_scope='lab', now=NOW)
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(claim, index) for index in range(2)]
            results = [future.result(timeout=15) for future in futures]
        self.assertEqual(sum(value is not None for value in results), 1)
        self.assertEqual(len(self.cadence_rows()['notification_deliveries']), 1)

    def test_cadence_parallel_configuration_is_idempotent_and_profile_is_immutable(self):
        self.cadence_job()
        repositories = [self.cadence_repository(), self.cadence_repository(self.independent_storage())]; barrier = Barrier(2)
        def configure(index):
            barrier.wait(timeout=5)
            return self.configure_cadence(repository=repositories[index])
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(configure, index) for index in range(2)]
            self.assertEqual(futures[0].result(timeout=15), futures[1].result(timeout=15))
        before = self.cadence_rows()
        with self.assertRaises(OutboxConflictError):
            self.configure_cadence(policy=DispatchCadence(1))
        with self.assertRaises(OutboxConflictError):
            self.configure_cadence(provider='discord')
        self.assertEqual(self.cadence_rows(), before)

    def test_cadence_restart_reconfiguration_and_metadata_inspection_do_not_reset_slot(self):
        job = self.cadence_job(); self.configure_cadence(); repo = self.cadence_repository()
        claimed = repo.claim(job.job_id, network_scope='lab', now=NOW)
        repo.complete(job.job_id, claimed.active_attempt_id, network_scope='lab', now=NOW, outcome='sent')
        before = self.cadence_rows(); self.storage.close(); self.storage.initialize()
        self.assertEqual(self.configure_cadence(now=NOW + timedelta(seconds=100))['next_attempt_at'], (NOW + timedelta(seconds=10)).isoformat())
        handler = CommandHandler(DeviceRegistry(), outbox_repository=self.cadence_repository(), detection_scope='lab', allowed_users={'telegram': {'10'}})
        reply = handler.handle('/outbox-job ' + job.job_id, platform='telegram', user_id='10')
        self.assertTrue(reply.ok, reply.text)
        self.assertEqual(reply.data['cadence']['minimum_interval_seconds'], 10)
        self.assertIn('Destination next eligible', reply.text)
        self.assertEqual(self.cadence_rows(), before)

    def test_cadence_unconfigured_binding_does_not_consume_slot_and_public_claim_enforces_it(self):
        first = self.cadence_job(); second = self.cadence_job('second'); self.configure_cadence()
        provider = Mock(); provider.name = 'discord'; before = self.cadence_rows()
        self.assertFalse(self.cadence_dispatcher(provider).dispatch_one(first.job_id).attempted)
        self.assertEqual(self.cadence_rows(), before); provider.send.assert_not_called()
        repo = self.cadence_repository(); claimed = repo.claim(first.job_id, network_scope='lab', now=NOW)
        repo.complete(first.job_id, claimed.active_attempt_id, network_scope='lab', now=NOW, outcome='sent')
        self.assertIsNone(self.cadence_repository().claim(second.job_id, network_scope='lab', now=NOW + timedelta(seconds=9)))
        legacy = self.cadence_job('legacy', destination='unpaced-v1')
        self.assertIsNotNone(repo.claim(legacy.job_id, network_scope='lab', now=NOW))

    def test_cadence_claim_rollback_and_commit_acknowledgement_failure_never_send(self):
        job = self.cadence_job(); self.configure_cadence(); repo = self.cadence_repository(); before = self.cadence_rows()
        transaction = self.storage.transaction
        @contextmanager
        def rollback():
            with transaction() as connection:
                yield connection
                raise RuntimeError('fixture rollback')
        with patch.object(self.storage, 'transaction', side_effect=rollback):
            with self.assertRaises(RuntimeError):repo.claim(job.job_id, network_scope='lab', now=NOW)
        self.assertEqual(self.cadence_rows(), before)
        claim = repo.claim
        @contextmanager
        def lost_ack():
            with transaction() as connection:yield connection
            raise RuntimeError('fixture lost acknowledgement')
        def failed_claim(*args, **kwargs):
            with patch.object(self.storage, 'transaction', side_effect=lost_ack):return claim(*args, **kwargs)
        provider = Mock(); provider.name = 'telegram'
        with patch.object(repo, 'claim', side_effect=failed_claim):
            with self.assertRaises(RuntimeError):self.cadence_dispatcher(provider, repository=repo).dispatch_one(job.job_id)
        provider.send.assert_not_called()
        self.assertEqual(repo.get(job.job_id, network_scope='lab').status.value, 'in_flight')
        self.assertEqual(repo.get_cadence(network_scope='lab', destination='telegram-ops-v1')['last_started_at'], NOW.isoformat())

    def test_cadence_completion_failure_retains_claim_and_gap_without_resend(self):
        first = self.cadence_job(); second = self.cadence_job('second'); self.configure_cadence(); repo = self.cadence_repository()
        provider = Mock(); provider.name = 'telegram'
        with patch.object(repo, 'complete', side_effect=RuntimeError('fixture completion failure')):
            with self.assertRaises(RuntimeError):self.cadence_dispatcher(provider, repository=repo).dispatch_one(first.job_id)
        self.assertIsNone(repo.claim(second.job_id, network_scope='lab', now=NOW + timedelta(seconds=10)))
        self.assertFalse(self.cadence_dispatcher(provider).dispatch_one(first.job_id).attempted)
        self.assertEqual(provider.send.call_count, 1)

    def test_cadence_configuration_anchors_existing_attempts_and_checks_destination(self):
        job = self.cadence_job(); repo = self.cadence_repository()
        claimed = repo.claim(job.job_id, network_scope='lab', now=NOW)
        repo.complete(job.job_id, claimed.active_attempt_id, network_scope='lab', now=NOW, outcome='sent')
        state = self.configure_cadence(now=NOW + timedelta(seconds=5))
        self.assertEqual(state['last_started_at'], NOW.isoformat())
        self.assertEqual(state['next_attempt_at'], (NOW + timedelta(seconds=10)).isoformat())
        second = self.cadence_job('second')
        self.assertIsNone(repo.claim(second.job_id, network_scope='lab', now=NOW + timedelta(seconds=9)))
        self.assertIsNotNone(repo.claim(second.job_id, network_scope='lab', now=NOW + timedelta(seconds=10)))
        with self.assertRaises(OutboxConflictError):self.configure_cadence(destination='unadmitted-v1')

    def test_cadence_validation_corrupt_metadata_and_clock_regression_fail_closed(self):
        job = self.cadence_job(); repo = self.cadence_repository()
        with patch.object(self.storage, 'transaction') as transaction:
            with self.assertRaises(ValueError):self.configure_cadence(policy=10)
            with self.assertRaises(ValueError):self.configure_cadence(now=NOW.replace(tzinfo=None))
            transaction.assert_not_called()
        self.configure_cadence(); before = self.cadence_rows()
        self.assertIsNone(repo.claim(job.job_id, network_scope='lab', now=NOW - timedelta(seconds=1)))
        self.assertEqual(self.cadence_rows(), before)
        with self.storage.transaction() as connection:
            connection.execute('UPDATE notification_dispatch_cadence SET next_attempt_at=?', ('invalid-private-metadata',))
        before = self.cadence_rows()
        with self.assertRaises(ValueError):repo.claim(job.job_id, network_scope='lab', now=NOW)
        self.assertEqual(self.cadence_rows(), before)
        handler = CommandHandler(DeviceRegistry(), outbox_repository=repo, detection_scope='lab', allowed_users={'telegram': {'10'}})
        with self.assertLogs('services.commands.outbox', level='ERROR') as logs:
            response = handler.handle('/outbox-job ' + job.job_id, platform='telegram', user_id='10')
        self.assertFalse(response.ok); self.assertEqual(response.data, {})
        self.assertNotIn('invalid-private-metadata', response.text + str(logs.output))


class TestSQLiteDispatchCadence(DispatchCadenceContract, unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(); self.addCleanup(directory.cleanup)
        self.storage = SQLiteStorage(Path(directory.name) / 'cadence.db'); self.storage.initialize(); self.addCleanup(self.storage.close)

    def independent_storage(self):
        storage = SQLiteStorage(self.storage.database_path); storage.initialize(); self.addCleanup(storage.close); return storage

    def previous_cadence_schema(self):
        job = self.cadence_job()
        with self.storage.transaction() as connection:
            connection.execute('DROP TABLE notification_dispatch_cadence')
            connection.execute('UPDATE storage_metadata SET schema_version=16')
        self.storage.close(); return job

    def test_cadence_upgrade_preserves_jobs_without_configuring_policy(self):
        job = self.previous_cadence_schema(); self.storage.initialize(); repo = self.cadence_repository()
        self.assertEqual(repo.get(job.job_id, network_scope='lab'), job)
        self.assertIsNone(repo.get_cadence(network_scope='lab', destination='telegram-ops-v1'))

    def test_cadence_failed_upgrade_rolls_back_version_and_recovers(self):
        from services.storage.migrations import DISPATCH_CADENCE_STATEMENTS
        job = self.previous_cadence_schema()
        with patch('services.storage.sqlite.DISPATCH_CADENCE_STATEMENTS', DISPATCH_CADENCE_STATEMENTS + ('INVALID SQL',)):
            with self.assertRaises(StorageInitializationError):self.storage.initialize()
        with closing(sqlite3.connect(self.storage.database_path)) as connection:
            self.assertEqual(connection.execute('SELECT schema_version FROM storage_metadata').fetchone()[0], 16)
            self.assertIsNone(connection.execute("SELECT name FROM sqlite_master WHERE name='notification_dispatch_cadence'").fetchone())
        self.storage.initialize(); self.assertEqual(self.cadence_repository().get(job.job_id, network_scope='lab'), job)
