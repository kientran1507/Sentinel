"""Per-device rolling presence admission limits on disposable backends."""
import json
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import Barrier
from unittest.mock import patch

from services.alerting.admission import AdmissionPolicy
from services.alerting.engine import AlertType, Severity
from services.discovery.models import DeviceEventType
from services.storage import AlertRepository, OutboxConflictError, OutboxRepository, SQLiteStorage
from services.storage.base import StorageInitializationError
from tests.test_outbox_models import NOW, snapshot


class PresenceCooldownContract:
    def presence_repository(self, storage=None, **changes):
        return OutboxRepository(storage or self.storage, admission_policy=AdmissionPolicy(**(dict(presence_cooldown_seconds=600) | changes)))

    def presence_admit(self, key, seconds=0, recovered=False, repository=None, **changes):
        value = snapshot(alert_id=key)
        if recovered:
            value = replace(value, alert_type=AlertType.DEVICE_RECOVERED, event_type=DeviceEventType.DEVICE_RECOVERED, severity=Severity.INFO)
        value = replace(value, **changes.pop('snapshot_changes', {}))
        return (repository or self.presence_repository()).admit(**(dict(network_scope='lab', destination='presence-v1', provider='telegram',
            snapshot=value, created_at=NOW + timedelta(seconds=seconds)) | changes))

    def presence_rows(self):
        with self.storage.transaction() as connection:
            return {table: [dict(row) for row in connection.execute('SELECT * FROM ' + table + order).fetchall()]
                for table, order in (('notification_outbox', ' ORDER BY job_id'), ('notification_admissions', ' ORDER BY job_id'),
                                     ('notification_admission_policies', ' ORDER BY network_scope, destination'))}

    def test_presence_flapping_keeps_twenty_alerts_and_only_two_queued_messages(self):
        history = AlertRepository(self.storage)
        accepted = []
        for index in range(20):
            recovered = bool(index % 2)
            value = snapshot(alert_id='flap-' + str(index), event_id='event-' + str(index),
                             alert_type=AlertType.DEVICE_RECOVERED if recovered else AlertType.DEVICE_OFFLINE,
                             event_type=DeviceEventType.DEVICE_RECOVERED if recovered else DeviceEventType.DEVICE_OFFLINE,
                             severity=Severity.INFO if recovered else Severity.WARNING)
            history.save(value.to_alert())
            result = self.presence_admit(value.alert_id, seconds=index * 10, recovered=recovered, snapshot=value)
            if result.status == 'accepted':
                accepted.append(result.job.snapshot.alert_type)
            else:
                self.assertEqual(result.decision.reason, 'group-rate')
        self.assertEqual(accepted, [AlertType.DEVICE_OFFLINE, AlertType.DEVICE_RECOVERED])
        self.assertEqual(len(history.list()), 20)
        self.assertEqual(len(self.presence_repository().query_metadata(network_scope='lab')), 2)
        self.assertEqual(len(self.presence_repository().admission_decisions(network_scope='lab')), 20)

    def test_presence_rolling_boundary_and_suppressed_repeats_do_not_extend_timer(self):
        self.assertEqual(self.presence_admit('first', seconds=59).status, 'accepted')
        for second in (60, 599, 658.999999):
            self.assertEqual(self.presence_admit('repeat-' + str(second), seconds=second).decision.reason, 'group-rate')
        self.assertEqual(self.presence_admit('boundary', seconds=659).status, 'accepted')
        self.assertEqual(self.presence_admit('next', seconds=660).decision.reason, 'group-rate')

    def test_presence_scope_destination_device_and_transition_timers_are_independent(self):
        self.presence_admit('first')
        cases = ((True, {}), (False, {'snapshot_changes': {'mac_address': '02:11:22:33:44:66'}}),
                 (False, {'network_scope': 'other'}), (False, {'destination': 'discord-presence-v1', 'provider': 'discord'}))
        for index, (recovered, changes) in enumerate(cases):
            self.assertEqual(self.presence_admit('independent-' + str(index), seconds=5, recovered=recovered, **changes).status, 'accepted')
        self.assertEqual(self.presence_admit('rename-ip', seconds=6, snapshot_changes={
            'mac_address': '02-11-22-33-44-55', 'hostname': 'renamed', 'ip_address': '198.51.100.99'}).decision.reason, 'group-rate')
        self.assertEqual(self.presence_admit('recovery-repeat', seconds=7, recovered=True).decision.reason, 'group-rate')

    def test_presence_critical_discovery_unidentified_and_disabled_policy_keep_existing_rules(self):
        self.presence_admit('first')
        for index, changes in enumerate(({'severity': Severity.CRITICAL},
            {'alert_type': AlertType.UNKNOWN_DEVICE, 'event_type': DeviceEventType.DEVICE_DISCOVERED},
            {'mac_address': None}, {'mac_address': 'not-a-mac'})):
            for repeat in range(2):
                self.assertEqual(self.presence_admit(f'bypass-{index}-{repeat}', snapshot_changes=changes).status, 'accepted')
        disabled = self.presence_repository(presence_cooldown_seconds=0)
        for index in range(2):
            self.assertEqual(self.presence_admit('disabled-' + str(index), repository=disabled, destination='disabled-v1').status, 'accepted')

    def test_presence_replay_restart_and_terminal_jobs_preserve_original_timer(self):
        repository = self.presence_repository()
        first = self.presence_admit('first', repository=repository)
        claimed = repository.claim(first.job.job_id, network_scope='lab', now=NOW)
        repository.complete(first.job.job_id, claimed.active_attempt_id, network_scope='lab', now=NOW, outcome='sent')
        rejected = self.presence_admit('repeat', seconds=20)
        before = self.presence_rows()
        self.storage.close(); self.storage.initialize()
        repository = self.presence_repository()
        self.assertEqual(self.presence_admit('repeat', seconds=601, repository=repository), rejected)
        self.assertEqual(self.presence_admit('first', seconds=601).decision, first.decision)
        self.assertEqual(self.presence_rows(), before)
        self.assertEqual(self.presence_admit('after-restart', seconds=599).decision.reason, 'group-rate')
        self.assertEqual(self.presence_admit('at-expiry', seconds=600).status, 'accepted')

    def test_presence_concurrent_writers_admit_only_one_repeat_group(self):
        repositories = [self.presence_repository(), self.presence_repository(self.independent_storage())]
        barrier = Barrier(2)
        def admit(index):
            barrier.wait(timeout=5)
            return self.presence_admit('racer-' + str(index), repository=repositories[index])
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(admit, index) for index in range(2)]
            results = [future.result(timeout=15) for future in futures]
        self.assertEqual(sorted(result.status for result in results), ['accepted', 'rejected'])
        self.assertEqual([r.decision.reason for r in results if r.status == 'rejected'], ['group-rate'])

    def test_presence_legacy_profiles_default_disabled_and_new_profile_cannot_reset_timer(self):
        disabled = self.presence_repository(presence_cooldown_seconds=0)
        first = self.presence_admit('legacy', repository=disabled)
        with self.storage.transaction() as connection:
            row = connection.execute('SELECT policy FROM notification_admission_policies WHERE network_scope=? AND destination=?', ('lab', 'presence-v1')).fetchone()
            legacy = json.loads(row['policy']); del legacy['presence_cooldown_seconds']
            connection.execute('UPDATE notification_admission_policies SET policy=? WHERE network_scope=? AND destination=?', (json.dumps(legacy), 'lab', 'presence-v1'))
        self.assertEqual(self.presence_admit('legacy', repository=disabled), first)
        with self.assertRaises(OutboxConflictError):
            self.presence_admit('changed-profile')
        self.presence_admit('new-label', destination='presence-v2')
        with self.assertRaises(OutboxConflictError):
            self.presence_admit('disable-to-bypass', destination='presence-v2', repository=disabled)

    def test_presence_failed_admission_transaction_does_not_start_timer(self):
        repository = self.presence_repository()
        transaction = self.storage.transaction
        @contextmanager
        def broken():
            with transaction() as connection:
                class Connection:
                    def execute(self, query, parameters=()):
                        if query.startswith('INSERT INTO notification_admissions '):
                            raise RuntimeError('fixture admission write failure')
                        return connection.execute(query, parameters)
                yield Connection()
        with patch.object(self.storage, 'transaction', side_effect=broken):
            with self.assertRaises(RuntimeError):
                self.presence_admit('aborted', repository=repository)
        self.assertEqual(self.presence_rows(), {'notification_outbox': [], 'notification_admissions': [], 'notification_admission_policies': []})
        with self.assertRaises(ValueError):
            self.presence_admit('out-of-range', created_at=datetime.min.replace(tzinfo=timezone.utc))
        self.assertEqual(self.presence_rows(), {'notification_outbox': [], 'notification_admissions': [], 'notification_admission_policies': []})
        self.assertEqual(self.presence_admit('after-abort').status, 'accepted')

    def test_presence_pre_policy_jobs_are_preserved_without_invented_timer(self):
        original = self.presence_admit('old-job')
        with self.storage.transaction() as connection:
            connection.execute('DELETE FROM notification_admissions WHERE job_id=?', (original.job.job_id,))
        self.assertEqual(self.presence_admit('old-job').status, 'existing')
        self.assertEqual(self.presence_admit('first-tracked').status, 'accepted')
        self.assertEqual(self.presence_admit('tracked-repeat').decision.reason, 'group-rate')


class TestSQLitePresenceCooldown(PresenceCooldownContract, unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(); self.addCleanup(directory.cleanup)
        self.storage = SQLiteStorage(Path(directory.name) / 'presence.db'); self.storage.initialize()
        self.addCleanup(self.storage.close)

    def independent_storage(self):
        storage = SQLiteStorage(self.storage.database_path); storage.initialize()
        self.addCleanup(storage.close)
        return storage

    def previous_presence_schema(self):
        original = self.presence_admit('preserved')
        with self.storage.transaction() as connection:
            connection.execute('DROP INDEX idx_admissions_group_time')
            connection.execute('UPDATE storage_metadata SET schema_version=15')
        self.storage.close()
        return original

    def test_presence_index_upgrade_preserves_original_job_and_decision(self):
        original = self.previous_presence_schema(); self.storage.initialize()
        repository = self.presence_repository()
        self.assertEqual(repository.get(original.job.job_id, network_scope='lab'), original.job)
        self.assertEqual(repository.get_admission(original.job.job_id, network_scope='lab'), original.decision)

    def test_presence_failed_index_upgrade_rolls_back_and_recovers(self):
        from services.storage.migrations import PRESENCE_COOLDOWN_STATEMENTS
        original = self.previous_presence_schema()
        with patch('services.storage.sqlite.PRESENCE_COOLDOWN_STATEMENTS', PRESENCE_COOLDOWN_STATEMENTS + ('INVALID SQL',)):
            with self.assertRaises(StorageInitializationError):
                self.storage.initialize()
        with closing(sqlite3.connect(self.storage.database_path)) as connection:
            self.assertEqual(connection.execute('SELECT schema_version FROM storage_metadata').fetchone()[0], 15)
            self.assertIsNone(connection.execute("SELECT name FROM sqlite_master WHERE name='idx_admissions_group_time'").fetchone())
        self.storage.initialize()
        self.assertEqual(self.presence_repository().get(original.job.job_id, network_scope='lab'), original.job)
