"""Pinned identity and shared transport limits on temporary SQLite/PostgreSQL."""
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from datetime import timedelta
from pathlib import Path
from threading import Barrier
from types import SimpleNamespace
from unittest.mock import Mock, patch

from services.alerting.dispatch import OutboxDispatcher
from services.alerting.outbox import DispatchCadence, RetryPolicy
from services.alerting.transport import RemoteBinding, TransportFeedback, RetryableSendError, RejectedSendError
from services.commands.handler import CommandHandler
from services.discovery.device_registry import DeviceRegistry
from services.storage import OutboxRepository, SQLiteStorage
from services.storage.block_recovery import RecoveryError, review_block
from services.storage.base import StorageError, StorageInitializationError
from tests.test_outbox_models import NOW, snapshot
from tests.test_remote_adapters import TelegramQueueSender, TELEGRAM_TOKEN, reply, telegram_verified

BINDING = RemoteBinding.telegram('765432', '-100123')


class RemoteDeliveryContract:
    def remote_repo(self, storage=None):return OutboxRepository(storage or self.storage)

    def remote_job(self, key='first', **changes):
        return self.remote_repo().enqueue(**(dict(network_scope='lab', destination='telegram-v1', provider='telegram', snapshot=snapshot(alert_id=key), created_at=NOW) | changes))

    def remote_pin(self, binding=BINDING, scope='lab', destination='telegram-v1', repository=None):
        repo = repository or self.remote_repo()
        repo.configure_cadence(network_scope=scope, destination=destination, provider=binding.provider, policy=DispatchCadence(), now=NOW)
        return repo.configure_remote_binding(network_scope=scope, destination=destination, binding=binding, now=NOW)

    def test_poller_shares_slots_between_backlogged_aliases_across_idle_sweeps(self):
        now = NOW
        senders = {}
        delivered = []
        for label in ("first", "second"):
            sender = Mock()
            sender.name = "telegram"
            sender.binding = BINDING
            sender.send.side_effect = lambda alert: delivered.append(alert.alert_id)
            senders[label] = sender
            for number in range(3):
                self.remote_job(key=f"{label}-{number}", destination=label)
            self.remote_pin(destination=label)
        worker = OutboxDispatcher(self.remote_repo(), network_scope="lab",
                                  destinations=senders, clock=lambda: now)
        for second in range(61):
            now = NOW + timedelta(seconds=second)
            worker.poll_configured_destinations()
        self.assertEqual([key.split("-")[0] for key in delivered], ["first", "second"] * 3)
        self.assertEqual(len(set(delivered)), 6)

    def remote_dispatcher(self, sender, now=NOW, scope='lab', destination='telegram-v1', repository=None):
        return OutboxDispatcher(repository or self.remote_repo(), network_scope=scope, destinations={destination: sender}, clock=lambda: now)

    def remote_sender(self, binding=BINDING, feedback=None, error=None):
        sender = SimpleNamespace(name=binding.provider, binding=binding, send=Mock(return_value=feedback))
        if error:sender.send.side_effect = error
        return sender

    def remote_rows(self):
        with self.storage.transaction() as connection:
            return {table: [dict(row) for row in connection.execute('SELECT * FROM ' + table + ' ORDER BY 1,2').fetchall()]
                for table in ('notification_outbox', 'notification_outbox_attempts', 'notification_deliveries',
                    'notification_remote_bindings', 'notification_transport_limits', 'notification_dispatch_cadence', 'notification_admission_policies')}

    def test_startup_pin_conflict_rolls_back_all_destinations_and_allows_retry(self):
        repo = self.remote_repo()
        settings = dict(network_scope="lab", cadence=DispatchCadence(), now=NOW)
        repo.configure_pinned_destinations(bindings={"second": BINDING}, **settings)
        before = self.remote_rows()
        changed = RemoteBinding.telegram("765432", "-100999")
        with self.assertRaises(StorageError):
            repo.configure_pinned_destinations(bindings={"first": changed, "second": changed}, **settings)
        self.assertEqual(self.remote_rows(), before)
        bindings = {"first": changed, "second": BINDING}
        repo.configure_pinned_destinations(bindings=bindings, **settings)
        for label, binding in bindings.items():
            self.assertEqual(repo.get_remote_binding(network_scope="lab", destination=label), binding)
        saved = self.remote_rows()
        repo.configure_pinned_destinations(bindings=bindings, **settings)
        self.assertEqual(self.remote_rows(), saved)

    def test_remote_configuration_requires_existing_policies_and_never_backfills_unbound_jobs(self):
        repo = self.remote_repo()
        with self.assertRaises(StorageError):repo.configure_remote_binding(network_scope='lab', destination='telegram-v1', binding=BINDING, now=NOW)
        job = self.remote_job()
        self.assertIsNone(repo.get_remote_binding(network_scope='lab', destination='telegram-v1'))
        with self.assertRaises(StorageError):repo.configure_remote_binding(network_scope='lab', destination='telegram-v1', binding=BINDING, now=NOW)
        self.remote_pin(); before = self.remote_rows(); self.remote_pin()
        self.assertEqual(self.remote_rows(), before)
        self.assertEqual(repo.get(job.job_id, network_scope='lab'), job)
        self.assertEqual(repo.get_remote_binding(network_scope='lab', destination='telegram-v1'), BINDING)
        self.assertIsNone(repo.get_remote_binding(network_scope='other', destination='telegram-v1'))

    def test_remote_changed_missing_or_wrong_sender_identity_consumes_no_attempt(self):
        job = self.remote_job(); self.remote_pin(); repo = self.remote_repo(); before = self.remote_rows()
        changed = RemoteBinding.telegram('765432', '-100999')
        with self.assertRaises(StorageError):self.remote_pin(binding=changed)
        for value in (None, changed):
            with self.assertRaises(StorageError):repo.claim(job.job_id, network_scope='lab', now=NOW, binding=value)
        sender = self.remote_sender(changed)
        self.assertEqual(self.remote_dispatcher(sender).dispatch_one(job.job_id).reason, 'unverified-destination')
        sender.send.assert_not_called(); self.assertEqual(self.remote_rows(), before)

    def test_remote_https_sender_is_not_used_without_explicit_pin(self):
        job = self.remote_job(); transport = Mock(); sender = TelegramQueueSender(TELEGRAM_TOKEN, '-100123', transport)
        self.assertFalse(self.remote_dispatcher(sender).dispatch_one(job.job_id).attempted)
        transport.request.assert_not_called(); self.assertEqual(self.remote_repo().get(job.job_id, network_scope='lab'), job)

    def test_remote_rate_delay_survives_restart_and_alias_configuration_without_early_retry(self):
        job = self.remote_job(); self.remote_pin(); transport = Mock()
        transport.request.side_effect = [reply(dict(ok=False, error_code=429, parameters=dict(retry_after=300)), 429)]
        sender = TelegramQueueSender(TELEGRAM_TOKEN, '-100123', transport)
        result = self.remote_dispatcher(sender).dispatch_one(job.job_id)
        self.assertEqual((result.job.status.value, result.job.next_attempt_at), ('retry_wait', NOW + timedelta(seconds=300)))
        self.storage.close(); self.storage.initialize()
        alias = self.remote_job('alias', network_scope='other', destination='telegram-alias-v1')
        self.remote_pin(scope='other', destination='telegram-alias-v1')
        provider = self.remote_sender()
        self.assertFalse(self.remote_dispatcher(provider, NOW + timedelta(seconds=299), 'other', 'telegram-alias-v1').dispatch_one(alias.job_id).attempted)
        provider.send.assert_not_called()
        self.assertTrue(self.remote_dispatcher(provider, NOW + timedelta(seconds=300), 'other', 'telegram-alias-v1').dispatch_one(alias.job_id).attempted)
        self.assertEqual(provider.send.call_count, 1)

    def test_remote_discord_global_pause_covers_other_webhooks_but_not_telegram_accounts(self):
        first = self.remote_job(provider='discord', destination='discord-a-v1'); a = RemoteBinding.discord('111', '333'); self.remote_pin(a, destination='discord-a-v1')
        second = self.remote_job('second', provider='discord', destination='discord-b-v1'); b = RemoteBinding.discord('222', '444'); self.remote_pin(b, destination='discord-b-v1')
        blocked = self.remote_sender(a, error=RetryableSendError(feedback=TransportFeedback(120, 'provider')))
        self.assertTrue(self.remote_dispatcher(blocked, destination='discord-a-v1').dispatch_one(first.job_id).attempted)
        other = self.remote_sender(b)
        self.assertFalse(self.remote_dispatcher(other, NOW + timedelta(seconds=119), destination='discord-b-v1').dispatch_one(second.job_id).attempted)
        telegram = self.remote_job('telegram'); self.remote_pin()
        self.assertTrue(self.remote_dispatcher(self.remote_sender()).dispatch_one(telegram.job_id).attempted)

    def test_remote_exhausted_job_still_protects_other_work_from_provider_wait(self):
        first = self.remote_job(policy=RetryPolicy(1, ())); self.remote_pin()
        second = self.remote_job('second')
        sender = self.remote_sender(error=RetryableSendError(feedback=TransportFeedback(400, 'account')))
        result = self.remote_dispatcher(sender).dispatch_one(first.job_id)
        self.assertEqual(result.job.status.value, 'failed')
        self.assertIsNone(self.remote_repo().claim(second.job_id, network_scope='lab', now=NOW + timedelta(seconds=399), binding=BINDING))
        self.assertIsNotNone(self.remote_repo().claim(second.job_id, network_scope='lab', now=NOW + timedelta(seconds=400), binding=BINDING))

    def test_remote_success_headers_pause_later_work_and_completion_replay_does_not_extend_pause(self):
        job = self.remote_job(); self.remote_pin(); repo = self.remote_repo()
        result = self.remote_dispatcher(self.remote_sender(feedback=TransportFeedback(45))).dispatch_one(job.job_id)
        self.assertEqual(result.job.status.value, 'sent'); before = self.remote_rows()
        with self.storage.transaction() as connection:
            attempt = connection.execute('SELECT attempt_id FROM notification_outbox_attempts WHERE job_id=?', (job.job_id,)).fetchone()['attempt_id']
        repo.complete(job.job_id, attempt, network_scope='lab', now=NOW + timedelta(seconds=100), outcome='sent', feedback=TransportFeedback(900))
        self.assertEqual(self.remote_rows(), before)
        self.assertEqual(repo.inspect_transport(network_scope='lab', destination='telegram-v1')['next_allowed_at'], (NOW + timedelta(seconds=45)).isoformat())

    def test_remote_blocked_account_cannot_be_reset_by_rotation_alias_or_reconfiguration(self):
        job = self.remote_job(); self.remote_pin()
        sender = self.remote_sender(error=RejectedSendError(feedback=TransportFeedback(blocked=True, limit_scope='account')))
        self.assertEqual(self.remote_dispatcher(sender).dispatch_one(job.job_id).job.status.value, 'failed')
        alias = self.remote_job('alias', destination='telegram-new-v1'); self.remote_pin(destination='telegram-new-v1')
        self.remote_pin()
        rotated = self.remote_sender()
        self.assertFalse(self.remote_dispatcher(rotated, NOW + timedelta(days=1), destination='telegram-new-v1').dispatch_one(alias.job_id).attempted)
        rotated.send.assert_not_called()
        self.assertTrue(self.remote_repo().inspect_transport(network_scope='lab', destination='telegram-new-v1')['blocked'])

        handler = CommandHandler(DeviceRegistry(), outbox_repository=self.remote_repo(), detection_scope="lab",
                                 allowed_users={"telegram": {"10"}})
        detail = handler.handle("/outbox-job " + alias.job_id, platform="telegram", user_id="10")
        self.assertTrue(detail.ok)
        self.assertIn("blocked until operator review", detail.text)
        self.assertNotIn("Shared provider next eligible", detail.text)

    def test_admin_block_release_resumes_queued_work_and_preserves_uncertain_send(self):
        from services.alerting.transport import UncertainSendError

        repo = self.remote_repo()
        original = self.remote_job()
        self.remote_pin()
        pending = self.remote_job("queued")
        error = UncertainSendError(feedback=TransportFeedback(120, "account", blocked=True))
        uncertain = self.remote_dispatcher(self.remote_sender(error=error)).dispatch_one(original.job_id).job
        self.assertEqual(uncertain.status.value, "uncertain")
        options = dict(scope="lab", destination="telegram-v1", level="account")
        with self.storage.transaction() as db:
            stale = review_block(db, **options)["preview_id"]
        self.remote_job("other", network_scope="other", destination="alias")
        self.remote_pin(scope="other", destination="alias")
        with self.assertRaises(RecoveryError), self.storage.transaction() as db:
            review_block(db, **options, token=stale, actor_uid=1000, reason="verified recipient")
        with self.storage.transaction() as db:
            preview = review_block(db, **options)
        self.assertEqual(preview["affected"], [("lab", "telegram-v1"), ("other", "alias")])
        apply = dict(token=preview["preview_id"], actor_uid=1000, reason="verified recipient")
        with self.assertRaises(RuntimeError), self.storage.transaction() as db:
            review_block(db, **options, **apply)
            raise RuntimeError("abort transaction")
        with self.storage.transaction() as db:
            self.assertEqual(review_block(db, **options), preview)
            receipt = review_block(db, **options, **apply)
        with self.assertRaises(RecoveryError), self.storage.transaction() as db:
            review_block(db, **options, **apply)
        with self.storage.transaction() as db:
            audit = db.execute("SELECT preview_id, actor_uid, reason FROM notification_block_releases").fetchall()
        self.assertEqual([(a["preview_id"], a["actor_uid"], a["reason"]) for a in audit],
                         [(receipt["receipt"], "1000", "verified recipient")])
        sender = self.remote_sender()
        self.assertFalse(self.remote_dispatcher(sender, NOW + timedelta(seconds=119)).dispatch_one(pending.job_id).attempted)
        worker = self.remote_dispatcher(sender, NOW + timedelta(seconds=120))
        worker.poll_configured_destinations()
        worker.poll_configured_destinations()
        sender.send.assert_called_once()
        self.assertEqual(repo.get(original.job_id, network_scope="lab"), uncertain)
        self.assertEqual(repo.get(pending.job_id, network_scope="lab").status.value, "sent")

    def test_remote_concurrent_aliases_in_other_scopes_share_one_exclusive_account_slot(self):
        jobs = [self.remote_job(), self.remote_job('second', network_scope='other', destination='telegram-alias-v1')]
        self.remote_pin(); self.remote_pin(scope='other', destination='telegram-alias-v1')
        repos = [self.remote_repo(), self.remote_repo(self.independent_storage())]; scopes = ['lab', 'other']; barrier = Barrier(2)
        def claim(index):
            barrier.wait(timeout=5); return repos[index].claim(jobs[index].job_id, network_scope=scopes[index], now=NOW, binding=BINDING)
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(claim, index) for index in range(2)]; results = [future.result(timeout=15) for future in futures]
        self.assertEqual(sum(value is not None for value in results), 1)
        self.assertEqual(len(self.remote_rows()['notification_deliveries']), 1)

    def test_remote_pin_claim_and_feedback_failures_roll_back_all_related_state(self):
        job = self.remote_job(); repo = self.remote_repo()
        repo.configure_cadence(network_scope='lab', destination='telegram-v1', provider='telegram', policy=DispatchCadence(), now=NOW)
        transaction = self.storage.transaction
        @contextmanager
        def broken():
            with transaction() as connection:
                yield connection
                raise RuntimeError('fixture transaction rollback')
        before = self.remote_rows()
        with patch.object(self.storage, 'transaction', side_effect=broken):
            with self.assertRaises(RuntimeError):repo.configure_remote_binding(network_scope='lab', destination='telegram-v1', binding=BINDING, now=NOW)
        self.assertEqual(self.remote_rows(), before); self.remote_pin(); before = self.remote_rows()
        with patch.object(self.storage, 'transaction', side_effect=broken):
            with self.assertRaises(RuntimeError):repo.claim(job.job_id, network_scope='lab', now=NOW, binding=BINDING)
        self.assertEqual(self.remote_rows(), before)
        claimed = repo.claim(job.job_id, network_scope='lab', now=NOW, binding=BINDING); before = self.remote_rows()
        with patch.object(self.storage, 'transaction', side_effect=broken):
            with self.assertRaises(RuntimeError):repo.complete(job.job_id, claimed.active_attempt_id, network_scope='lab', outcome='retry', now=NOW, feedback=TransportFeedback(300, 'account'))
        self.assertEqual(self.remote_rows(), before)

    def test_remote_unknown_rate_or_destination_blocks_without_raw_response_persistence(self):
        job = self.remote_job(); self.remote_pin(); transport = Mock()
        transport.request.return_value = reply(dict(ok=True, result=dict(id=999, is_bot=True)))
        result = self.remote_dispatcher(TelegramQueueSender(TELEGRAM_TOKEN, '-100123', transport)).dispatch_one(job.job_id)
        self.assertEqual(result.job.status.value, 'failed'); self.assertEqual(transport.request.call_count, 1)
        self.assertTrue(self.remote_repo().inspect_transport(network_scope='lab', destination='telegram-v1')['blocked'])
        self.assertNotIn('fixture_token', str(self.remote_rows()))

    def test_remote_inspection_is_scope_controlled_read_only_and_hides_identity_digests(self):
        job = self.remote_job(); self.remote_pin(); before = self.remote_rows(); repo = self.remote_repo()
        handler = CommandHandler(DeviceRegistry(), outbox_repository=repo, detection_scope='lab', allowed_users={'telegram': {'10'}})
        transaction = self.storage.transaction
        @contextmanager
        def read_only():
            with transaction() as connection:
                case = self
                class Connection:
                    def execute(self, query, params=()):
                        case.assertTrue(query.lstrip().startswith('SELECT')); case.assertNotIn('snapshot', query.lower())
                        return connection.execute(query, params)
                yield Connection()
        with patch.object(self.storage, 'transaction', side_effect=read_only):
            response = handler.handle('/outbox-job ' + job.job_id, platform='telegram', user_id='10')
        self.assertTrue(response.ok, response.text)
        self.assertNotIn(BINDING.identity_digest, str(response.data)); self.assertNotIn(BINDING.account_group, str(response.data))
        self.assertEqual(set(response.data['transport']), {'provider', 'blocked', 'next_allowed_at'})
        self.assertEqual(self.remote_rows(), before)
        handler.detection_scope = 'other'
        self.assertFalse(handler.handle('/outbox-job ' + job.job_id, platform='telegram', user_id='10').ok)

    def test_remote_prior_attempts_cannot_be_silently_assigned_a_remote_identity(self):
        job = self.remote_job(); repo = self.remote_repo(); claimed = repo.claim(job.job_id, network_scope='lab', now=NOW)
        repo.complete(job.job_id, claimed.active_attempt_id, network_scope='lab', outcome='sent', now=NOW)
        repo.configure_cadence(network_scope='lab', destination='telegram-v1', provider='telegram', policy=DispatchCadence(), now=NOW)
        before = self.remote_rows()
        with self.assertRaises(StorageError):repo.configure_remote_binding(network_scope='lab', destination='telegram-v1', binding=BINDING, now=NOW)
        self.assertEqual(self.remote_rows(), before)

    def test_remote_get_timeout_retries_but_post_timeout_stops_without_duplicate_send(self):
        job = self.remote_job(); self.remote_pin(); transport = Mock()
        transport.request.side_effect = [TimeoutError('fixture private diagnostic'), telegram_verified(), TimeoutError('fixture private diagnostic')]
        sender = TelegramQueueSender(TELEGRAM_TOKEN, '-100123', transport)
        self.assertEqual(self.remote_dispatcher(sender).dispatch_one(job.job_id).job.status.value, 'retry_wait')
        self.assertEqual(self.remote_dispatcher(sender, NOW + timedelta(seconds=30)).dispatch_one(job.job_id).job.status.value, 'uncertain')
        self.assertFalse(self.remote_dispatcher(sender, NOW + timedelta(days=1)).dispatch_one(job.job_id).attempted)
        self.assertEqual(transport.request.call_count, 3)
        self.assertNotIn('fixture private diagnostic', str(self.remote_rows()))

    def test_remote_completion_commit_ack_loss_preserves_wait_without_reapplying_or_resending(self):
        job = self.remote_job(); self.remote_pin(); repo = self.remote_repo(); complete = repo.complete; transaction = self.storage.transaction
        @contextmanager
        def lost_ack():
            with transaction() as connection:yield connection
            raise RuntimeError('fixture lost acknowledgement')
        def interrupted(*args, **kwargs):
            with patch.object(self.storage, 'transaction', side_effect=lost_ack):return complete(*args, **kwargs)
        sender = self.remote_sender(feedback=TransportFeedback(300, 'account'))
        with patch.object(repo, 'complete', side_effect=interrupted):
            with self.assertRaises(RuntimeError):self.remote_dispatcher(sender, repository=repo).dispatch_one(job.job_id)
        self.assertEqual(repo.get(job.job_id, network_scope='lab').status.value, 'sent')
        self.assertEqual(repo.inspect_transport(network_scope='lab', destination='telegram-v1')['next_allowed_at'], (NOW + timedelta(seconds=300)).isoformat())
        self.assertFalse(self.remote_dispatcher(sender, NOW + timedelta(days=1)).dispatch_one(job.job_id).attempted)
        self.assertEqual(sender.send.call_count, 1)


class TestSQLiteRemoteDelivery(RemoteDeliveryContract, unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(); self.addCleanup(directory.cleanup)
        self.storage = SQLiteStorage(Path(directory.name) / 'remote.db'); self.storage.initialize(); self.addCleanup(self.storage.close)

    def independent_storage(self):
        storage = SQLiteStorage(self.storage.database_path); storage.initialize(); self.addCleanup(storage.close); return storage

    def test_admin_cli_previews_applies_and_reads_receipt_on_existing_sqlite(self):
        import json
        from io import StringIO
        from scripts.sentinel import main

        job = self.remote_job()
        self.remote_pin()
        sender = self.remote_sender(error=RejectedSendError(feedback=TransportFeedback(blocked=True)))
        self.remote_dispatcher(sender).dispatch_one(job.job_id)
        args = ["notification", "review-block", "--sqlite", str(self.storage.database_path),
                "--scope", "lab", "--destination", "telegram-v1", "--level", "resource"]
        with patch("scripts.block_recovery.admin_uid", return_value=1000):
            out = StringIO()
            self.assertEqual(main(args, output=out), 0)
            token = json.loads(out.getvalue())["preview_id"]
            out = StringIO()
            self.assertEqual(main(args + ["--apply", token, "--reason", "corrected provider setup"], output=out), 0)
            self.assertEqual(json.loads(out.getvalue())["receipt"], token)
            out = StringIO()
            self.assertEqual(main(args + ["--receipt", token], output=out), 0)
            self.assertEqual(json.loads(out.getvalue())["reason"], "corrected provider setup")
            out = StringIO()
            self.assertEqual(main(args, output=out), 0)
            self.assertFalse(json.loads(out.getvalue())["blocked"])

    def previous_remote_schema(self):
        job = self.remote_job()
        with self.storage.transaction() as connection:
            connection.execute('DROP TABLE notification_remote_bindings'); connection.execute('DROP TABLE notification_transport_limits')
            connection.execute('UPDATE storage_metadata SET schema_version=17')
        self.storage.close(); return job

    def test_remote_upgrade_preserves_jobs_without_pins_or_limits(self):
        job = self.previous_remote_schema(); self.storage.initialize(); repo = self.remote_repo()
        self.assertEqual(repo.get(job.job_id, network_scope='lab'), job)
        self.assertIsNone(repo.get_remote_binding(network_scope='lab', destination='telegram-v1'))
        self.assertEqual(self.remote_rows()['notification_transport_limits'], [])

    def test_remote_failed_upgrade_rolls_back_previous_schema_and_recovers(self):
        from services.storage.migrations import REMOTE_DELIVERY_STATEMENTS
        job = self.previous_remote_schema()
        with patch('services.storage.sqlite.REMOTE_DELIVERY_STATEMENTS', REMOTE_DELIVERY_STATEMENTS + ('INVALID SQL',)):
            with self.assertRaises(StorageInitializationError):self.storage.initialize()
        with closing(sqlite3.connect(self.storage.database_path)) as connection:
            self.assertEqual(connection.execute('SELECT schema_version FROM storage_metadata').fetchone()[0], 17)
            self.assertIsNone(connection.execute("SELECT name FROM sqlite_master WHERE name='notification_remote_bindings'").fetchone())
        self.storage.initialize(); self.assertEqual(self.remote_repo().get(job.job_id, network_scope='lab'), job)
