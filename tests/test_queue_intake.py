"""Queue-only intake shared by SQLite/PostgreSQL; no real provider is called."""
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from threading import Barrier
from unittest.mock import Mock, patch

from services.alerting.admission import AdmissionPolicy
from services.alerting.dispatch import OutboxDispatcher
from services.alerting.queued import QueueConfiguration, QueueDestination, QueuedNotificationManager
from services.discovery.models import DeviceEventType
from services.storage import OutboxRepository, SQLiteStorage
from tests.test_outbox_models import NOW, snapshot


class QueueIntakeContract:
    def queue_configuration(self):
        return QueueConfiguration((QueueDestination('telegram-ops-v1', 'telegram'), QueueDestination('discord-ops-v1', 'discord')),
                                  AdmissionPolicy(presence_cooldown_seconds=600))

    def queue_manager(self, storage=None, clock=None):
        config = self.queue_configuration()
        repository = OutboxRepository(storage or self.storage, admission_policy=config.admission_policy)
        return QueuedNotificationManager(repository, network_scope='lab', configuration=config, clock=clock or (lambda: NOW))

    def intake_rows(self):
        with self.storage.transaction() as connection:
            return {table: [dict(row) for row in connection.execute('SELECT * FROM ' + table + order).fetchall()]
                for table, order in (('notification_outbox', ' ORDER BY job_id'), ('notification_admissions', ' ORDER BY job_id'),
                    ('notification_admission_policies', ' ORDER BY network_scope, destination'),
                    ('notification_deliveries', ' ORDER BY attempt_id'), ('notification_outbox_attempts', ' ORDER BY job_id, attempt_no'))}

    def test_queue_pipeline_preserves_twenty_transitions_and_only_admits_first_pair_per_destination(self):
        from services.alerting.engine import AlertEngine
        from services.commands.history import AlertHistory
        from services.discovery.event_bus import EventBus
        from services.discovery.models import DeviceEvent
        from services.storage import RuntimePersistence, PersistingNotificationManager
        persistence = RuntimePersistence(self.storage, network_scope='lab')
        now = [NOW]; manager = self.queue_manager(clock=lambda: now[0]); history = AlertHistory()
        engine = AlertEngine(PersistingNotificationManager(manager, persistence), alert_history=history)
        bus = EventBus(asynchronous=False); self.addCleanup(bus.close); engine.attach(bus)
        with patch('services.alerting.notifications.NotificationManager.notify') as immediate, patch('services.alerting.notifications.urlopen') as transport:
            for index in range(20):
                now[0] = NOW + timedelta(seconds=index * 10)
                event = DeviceEvent(DeviceEventType.DEVICE_RECOVERED if index % 2 else DeviceEventType.DEVICE_OFFLINE,
                    '02:11:22:33:44:55', event_id='flap-' + str(index), timestamp=now[0], ip_address='198.51.100.10')
                persistence.persist_event(event); bus.publish(event)
                self.assertIsNotNone(persistence.events.get(event.event_id))
            immediate.assert_not_called(); transport.assert_not_called()
        self.assertEqual(len(history.recent(100)), 20)
        self.assertEqual(len(persistence.alerts.list()), 20)
        rows = self.intake_rows()
        self.assertEqual(len(rows['notification_outbox']), 4)
        self.assertEqual(len(rows['notification_admissions']), 40)
        self.assertEqual(sum(row['status'] == 'rejected' and row['reason'] == 'group-rate' for row in rows['notification_admissions']), 36)
        self.assertEqual(rows['notification_deliveries'], [])

    def test_queue_intake_returns_metadata_receipts_without_constructing_or_calling_providers(self):
        manager = self.queue_manager(); alert = snapshot(message='private-message').to_alert()
        with patch('services.alerting.notifications.NotificationManager.notify') as immediate, patch('services.alerting.notifications.urlopen') as transport:
            result = manager.notify(alert)
            immediate.assert_not_called(); transport.assert_not_called()
        self.assertEqual([value.status for value in result.receipts], ['accepted', 'accepted'])
        payload = result.to_dict(); self.assertEqual((payload['mode'], payload['provider_calls']), ('queue-only', 0))
        self.assertNotIn('private-message', str(payload)); self.assertNotIn('snapshot', str(payload))
        self.assertEqual(self.intake_rows()['notification_deliveries'], [])

    def test_queue_intake_replay_and_restart_keep_full_rows_and_original_snapshot(self):
        manager = self.queue_manager(); alert = snapshot().to_alert(); first = manager.notify(alert)
        before = self.intake_rows(); self.storage.close(); self.storage.initialize()
        second = self.queue_manager(clock=lambda: NOW + timedelta(seconds=100)).notify(alert)
        self.assertEqual(first, second); self.assertEqual(self.intake_rows(), before)
        conflict = replace(alert, message='different immutable content')
        with self.assertLogs('services.alerting.queued', level='ERROR'):
            result = self.queue_manager().notify(conflict)
        self.assertTrue(all(value.status == 'unavailable' for value in result.receipts))
        self.assertEqual(self.intake_rows(), before)

    def test_queue_destination_failure_isolated_without_sending_fallback_or_raw_diagnostics(self):
        manager = self.queue_manager(); admit = manager.repository.admit
        def partly_unavailable(**kwargs):
            if kwargs['destination'] == 'telegram-ops-v1':raise RuntimeError('private-database-credential')
            return admit(**kwargs)
        with patch.object(manager.repository, 'admit', side_effect=partly_unavailable), self.assertLogs('services.alerting.queued', level='ERROR') as logs:
            result = manager.notify(snapshot().to_alert())
        self.assertEqual([value.status for value in result.receipts], ['unavailable', 'accepted'])
        self.assertNotIn('private-database-credential', str(result.to_dict()) + str(logs.output))
        self.assertEqual(len(self.intake_rows()['notification_outbox']), 1)
        self.assertEqual(self.intake_rows()['notification_deliveries'], [])

    def test_queue_unavailable_storage_reports_failure_then_explicit_same_alert_replay_recovers(self):
        manager = self.queue_manager(); alert = snapshot().to_alert()
        with patch.object(self.storage, 'transaction', side_effect=RuntimeError('private-storage')), self.assertLogs('services.alerting.queued', level='ERROR'):
            result = manager.notify(alert)
        self.assertTrue(all(value.status == 'unavailable' for value in result.receipts))
        self.assertEqual(self.intake_rows()['notification_outbox'], [])
        recovered = manager.notify(alert)
        self.assertTrue(all(value.status == 'accepted' for value in recovered.receipts))
        self.assertEqual(len(self.intake_rows()['notification_outbox']), 2)

    def test_queue_lost_commit_acknowledgement_does_not_fallback_or_duplicate_on_replay(self):
        manager = self.queue_manager(); admit = manager.repository.admit; transaction = self.storage.transaction
        @contextmanager
        def lost_ack():
            with transaction() as connection:yield connection
            raise RuntimeError('fixture lost commit acknowledgement')
        def interrupted(**kwargs):
            if kwargs['destination'] == 'telegram-ops-v1':
                with patch.object(self.storage, 'transaction', side_effect=lost_ack):return admit(**kwargs)
            return admit(**kwargs)
        alert = snapshot().to_alert()
        with patch.object(manager.repository, 'admit', side_effect=interrupted), self.assertLogs('services.alerting.queued', level='ERROR'):
            first = manager.notify(alert)
        self.assertEqual([value.status for value in first.receipts], ['unavailable', 'accepted'])
        before = self.intake_rows(); second = manager.notify(alert)
        self.assertTrue(all(value.status == 'accepted' for value in second.receipts))
        self.assertEqual(self.intake_rows(), before)
        self.assertEqual(len(before['notification_outbox']), 2)

    def test_queue_suppression_and_pre_policy_receipts_do_not_claim_a_delivery(self):
        manager = self.queue_manager(); alert = snapshot().to_alert(); first = manager.notify(alert)
        repeated = manager.notify(replace(alert, alert_id='repeat'))
        self.assertEqual([(value.status, value.reason) for value in repeated.receipts], [('rejected', 'group-rate')] * 2)
        with self.storage.transaction() as connection:
            for receipt in first.receipts:connection.execute('DELETE FROM notification_admissions WHERE job_id=?', (receipt.job_id,))
        legacy = manager.notify(alert)
        self.assertEqual([value.status for value in legacy.receipts], ['existing', 'existing'])
        self.assertEqual(legacy.to_dict()['provider_calls'], 0)
        self.assertEqual(self.intake_rows()['notification_deliveries'], [])

    def test_queue_parallel_duplicate_intake_coalesces_jobs_across_independent_connections(self):
        managers = [self.queue_manager(), self.queue_manager(self.independent_storage())]; barrier = Barrier(2); alert = snapshot().to_alert()
        def admit(index):
            barrier.wait(timeout=5); return managers[index].notify(alert)
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(admit, index) for index in range(2)]
            left, right = [future.result(timeout=15) for future in futures]
        self.assertEqual(left, right)
        self.assertEqual(len(self.intake_rows()['notification_outbox']), 2)
        self.assertEqual(len(self.intake_rows()['notification_admissions']), 2)

    def test_queue_invalid_snapshot_or_clock_returns_safe_failure_without_database_access(self):
        manager = self.queue_manager()
        for alert, clock, reason in ((replace(snapshot().to_alert(), message='private-' + 'x' * 1001), lambda: NOW, 'invalid-alert'),
                                     (snapshot().to_alert(), lambda: NOW.replace(tzinfo=None), 'clock-unavailable')):
            manager.clock = clock
            with patch.object(manager.repository, 'admit') as admit, self.assertLogs('services.alerting.queued', level='ERROR') as logs:
                result = manager.notify(alert)
            admit.assert_not_called()
            self.assertEqual([value.reason for value in result.receipts], [reason, reason])
            self.assertNotIn('private-', str(result.to_dict()) + str(logs.output))

    def test_queue_intake_never_dispatches_but_explicit_fixture_dispatch_sends_each_job_once(self):
        manager = self.queue_manager(); alert = snapshot().to_alert(); result = manager.notify(alert)
        sent = []; bindings = {}
        for destination in manager.configuration.destinations:
            provider = Mock(); provider.name = destination.provider; provider.send.side_effect = lambda value: sent.append(value.alert_id)
            bindings[destination.label] = provider
        self.assertEqual(sent, [])
        dispatcher = OutboxDispatcher(manager.repository, network_scope='lab', destinations=bindings, clock=lambda: NOW)
        self.assertTrue(all(value.attempted for value in dispatcher.dispatch_due()))
        self.assertEqual(sent, [alert.alert_id, alert.alert_id])
        self.assertEqual(manager.notify(alert), result)
        self.assertEqual(dispatcher.dispatch_due(), [])
        self.assertEqual(len(sent), 2)
        self.assertTrue(all(row['status'] == 'sent' for row in self.intake_rows()['notification_outbox']))


class TestSQLiteQueueIntake(QueueIntakeContract, unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(); self.addCleanup(directory.cleanup)
        self.storage = SQLiteStorage(Path(directory.name) / 'queue-intake.db'); self.storage.initialize(); self.addCleanup(self.storage.close)

    def independent_storage(self):
        storage = SQLiteStorage(self.storage.database_path); storage.initialize(); self.addCleanup(storage.close); return storage
