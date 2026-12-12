from __future__ import annotations

import os
import tempfile
import threading
import unittest
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from scripts.sentinel import create_runtime
from services.alerting.presence_policy import PresenceNotificationPolicy
from services.alerting.engine import AlertEngine, AlertType, Severity
from services.alerting.notifications import NotificationManager, NotificationProvider
from services.discovery.event_bus import EventBus
from services.discovery.models import DeviceEvent, DeviceEventType, ZTEDevice
from services.detection import ActivityRule, CollectorFailureRule, default_rules
from services.storage import (
    AlertRepository,
    DeviceEventRepository,
    DeviceRepository,
    PersistingCollector,
    PersistingNotificationManager,
    RuntimePersistence,
    SQLiteStorage,
)


class RecordingProvider(NotificationProvider):
    name = "recording"

    def __init__(self):
        self.alerts = []

    def send(self, alert):
        self.alerts.append(alert)


class StaticCollector:
    def __init__(self, devices):
        self.devices = devices

    def collect(self):
        return self.devices


class TestRuntimePersistence(unittest.TestCase):
    @contextmanager
    def storage_context(self):
        directory = tempfile.TemporaryDirectory()
        storage = SQLiteStorage(Path(directory.name) / "sentinel.db")
        storage.initialize()
        try:
            yield storage
        finally:
            storage.close()
            directory.cleanup()

    def test_runtime_initializes_and_closes_shared_storage(self):
        with tempfile.TemporaryDirectory() as directory:
            path = str(Path(directory) / "runtime.db")
            environment = {
                "ZTE_ROUTER_URL": "http://router.local",
                "ZTE_USERNAME": "admin",
                "ZTE_PASSWORD": "password",
                "SENTINEL_STORAGE_BACKEND": "sqlite",
                "SENTINEL_DATABASE_PATH": path,
            }
            with patch.dict(os.environ, environment, clear=False):
                for policy in (None, CollectorFailureRule(threshold=5, window_seconds=60)):
                    with self.subTest(policy=policy):
                        activity_rules = (ActivityRule("AUTH-001", 2, 60),)
                        runtime = create_runtime(collector_failure_rule=policy, activity_rules=activity_rules)
                        try:
                            self.assertTrue(runtime.storage.is_initialized)
                            self.assertEqual(runtime.monitor.on_health.__name__, "persist_collector_health")
                            self.assertIs(runtime.monitor.on_health.__self__.storage, runtime.storage)
                            self.assertIs(runtime.command_service.handler.detection_repository.storage, runtime.storage)
                            self.assertIs(runtime.command_service.handler.incident_repository.storage, runtime.storage)
                            self.assertIs(runtime.command_service.handler.delivery_repository.storage, runtime.storage)
                            self.assertIs(runtime.command_service.handler.outbox_repository.storage, runtime.storage)
                            self.assertEqual(runtime.monitor.on_health.__self__.detection_engine.registry.rules,
                                             default_rules(collector_failure_rule=policy, activity_rules=activity_rules))
                            self.assertTrue(Path(path).is_file())
                            flush, retention = runtime.monitor.after_poll.args
                            self.assertEqual(flush.__name__, "flush_due")
                            self.assertFalse(retention.__self__.enabled)
                            self.assertEqual(runtime.monitor.collector.persistence.observation_throttle.heartbeat_seconds, 900)
                            self.assertEqual(runtime.event_bus._executor._max_workers, 1)
                            self.assertIsInstance(flush.__self__, PresenceNotificationPolicy)
                            self.assertIs(runtime.alert_engine.notification_manager.notifications, flush.__self__)
                        finally:
                            runtime.stop()
                        self.assertFalse(runtime.storage.is_initialized)

    def test_throttled_router_observations_store_changes_and_heartbeats_only(self):
        from services.discovery.models import ZTEObservation
        from services.storage.observation_throttle import RouterObservationThrottle
        with self.storage_context() as storage:
            persistence = RuntimePersistence(storage, observation_throttle=RouterObservationThrottle(900))
            start = datetime(2026, 12, 12, tzinfo=timezone.utc)
            for second in range(0, 1830, 30):
                interface = "LAN2" if second == 300 else "SSID5"
                persistence.persist_router_observations((ZTEObservation("zte_dhcp", start + timedelta(seconds=second), {
                    "ip_address": "192.168.2.6", "mac_address": "3a:b3:c4:c5:93:52", "interface": interface,
                    "remaining_lease": 3600 - second}),))
            with storage.transaction() as connection:
                stored = connection.execute("SELECT COUNT(*) AS n FROM security_events").fetchone()["n"]
            # 0 s, interface change at 300 s, change back at 330 s, then heartbeats at 1230 s.
            self.assertEqual(stored, 4)
            self.assertEqual(persistence.observation_throttle.skipped, 61 - 4)

    def test_runtime_rejects_invalid_presence_settings_before_opening_storage(self):
        with tempfile.TemporaryDirectory() as directory:
            environment = {
                "ZTE_ROUTER_URL": "http://router.local",
                "ZTE_USERNAME": "admin",
                "ZTE_PASSWORD": "password",
                "SENTINEL_STORAGE_BACKEND": "sqlite",
                "SENTINEL_DATABASE_PATH": str(Path(directory) / "runtime.db"),
                "SENTINEL_QUIET_PRESENCE_MACS": "not-a-mac",
            }
            with patch.dict(os.environ, environment, clear=False):
                with self.assertRaisesRegex(ValueError, "invalid MAC"):
                    create_runtime()
            self.assertFalse((Path(directory) / "runtime.db").exists())

    def test_snapshot_event_and_alert_follow_existing_pipeline(self):
        with self.storage_context() as storage:
            persistence = RuntimePersistence(storage)
            device = ZTEDevice(
                mac_address="AA-BB-CC-DD-EE-01",
                ip_address="192.168.1.10",
                hostname="desktop",
                first_seen=datetime(2026, 1, 1, tzinfo=timezone.utc),
                last_seen=datetime(2026, 1, 2, tzinfo=timezone.utc),
            )
            collector = PersistingCollector(StaticCollector([device]), persistence)
            self.assertEqual(collector.collect()[0].mac_address, "aa:bb:cc:dd:ee:01")

            provider = RecordingProvider()
            notifications = NotificationManager([provider], audit=persistence.delivery_audit)
            notifying = PersistingNotificationManager(notifications, persistence)
            bus = EventBus(asynchronous=False)
            engine = AlertEngine(notification_manager=notifying)
            engine.attach(bus)
            event = DeviceEvent(
                event_type=DeviceEventType.DEVICE_OFFLINE,
                mac_address=device.mac_address,
                ip_address=device.ip_address,
                hostname=device.hostname,
                device=device,
                event_id="runtime-event",
                timestamp=datetime(2026, 1, 3, tzinfo=timezone.utc),
            )
            persistence.persist_event(event)
            bus.publish(event)

            self.assertIsNotNone(DeviceRepository(storage).get(mac_address=device.mac_address))
            self.assertEqual(DeviceEventRepository(storage).get("runtime-event").event_id, "runtime-event")
            self.assertEqual(len(provider.alerts), 1)
            self.assertEqual(AlertRepository(storage).get(provider.alerts[0].alert_id).alert_id, provider.alerts[0].alert_id)
            self.assertEqual(provider.alerts[0].alert_type, AlertType.DEVICE_OFFLINE)
            self.assertEqual(provider.alerts[0].severity, Severity.WARNING)
            deliveries = persistence.deliveries.query(network_scope=persistence.assets.network_scope)
            self.assertEqual(len(deliveries), 1)
            self.assertEqual(deliveries[0].status.value, "succeeded")
            self.assertEqual(deliveries[0].alert_id, provider.alerts[0].alert_id)

    def test_shared_storage_supports_monitor_thread_writes(self):
        with self.storage_context() as storage:
            persistence = RuntimePersistence(storage)
            device = ZTEDevice(mac_address="AA-BB-CC-DD-EE-03", ip_address="192.168.1.30")
            worker = threading.Thread(target=persistence.persist_devices, args=([device],))

            worker.start()
            worker.join()

            self.assertIsNotNone(DeviceRepository(storage).get(mac_address=device.mac_address))

    def test_persistence_failure_does_not_block_pipeline(self):
        with tempfile.TemporaryDirectory() as directory:
            storage = SQLiteStorage(Path(directory) / "sentinel.db")
            storage.initialize()
            persistence = RuntimePersistence(storage)
            storage.close()
            device = ZTEDevice(mac_address="AA-BB-CC-DD-EE-02", ip_address="192.168.1.20")
            collector = PersistingCollector(StaticCollector([device]), persistence)
            self.assertEqual(len(collector.collect()), 1)

            provider = RecordingProvider()
            notifying = PersistingNotificationManager(NotificationManager([provider]), persistence)
            event = DeviceEvent(DeviceEventType.DEVICE_OFFLINE, device.mac_address, device=device)
            persistence.persist_event(event)
            alert = AlertEngine().handle_event(event)
            self.assertEqual(notifying.notify(alert), {"recording": True})
            self.assertEqual(len(provider.alerts), 1)


    def test_runtime_queue_configuration_is_validated_before_storage_is_opened(self):
        with patch('scripts.sentinel.SQLiteStorage') as sqlite, patch('scripts.sentinel.PostgreSQLStorage') as postgres:
            with self.assertRaises(ValueError):create_runtime(queued_delivery={})
            sqlite.assert_not_called(); postgres.assert_not_called()

    def test_runtime_explicit_queue_mode_never_constructs_immediate_senders_or_contacts_providers(self):
        from services.alerting.admission import AdmissionPolicy
        from services.alerting.queued import QueueConfiguration, QueueDestination, QueuedNotificationManager
        from services.storage import OutboxRepository
        from tests.test_outbox_models import snapshot
        config = QueueConfiguration((QueueDestination('telegram-v1', 'telegram'), QueueDestination('discord-v1', 'discord')),
                                    AdmissionPolicy(presence_cooldown_seconds=600))
        with tempfile.TemporaryDirectory() as directory:
            environment = dict(ZTE_ROUTER_URL='http://router.invalid', ZTE_USERNAME='fixture', ZTE_PASSWORD='fixture',
                SENTINEL_STORAGE_BACKEND='sqlite', SENTINEL_DATABASE_PATH=str(Path(directory) / 'queued.db'), SENTINEL_NETWORK_SCOPE='lab',
                DISCORD_WEBHOOK_URL='https://fixture.invalid/private', TELEGRAM_BOT_TOKEN='fixture-token', TELEGRAM_CHAT_ID='fixture-chat',
                SENTINEL_OFFLINE_NOTIFY_DELAY_SECONDS='0')
            with patch.dict(os.environ, environment, clear=True), patch('scripts.sentinel.NotificationManager') as immediate, \
                 patch('scripts.sentinel.ZTEH3601PClient'), patch('services.alerting.notifications.urlopen') as transport:
                runtime = create_runtime(queued_delivery=config)
                try:
                    self.assertIsInstance(runtime.alert_engine.notification_manager.notifications.notifications, QueuedNotificationManager)
                    self.assertEqual(runtime.alert_engine.notification_manager.notifications.repeat_cooldown, 0)
                    result = runtime.alert_engine.notification_manager.notify(snapshot().to_alert())
                    self.assertEqual([value.status for value in result.receipts], ['accepted', 'accepted'])
                    self.assertIsNotNone(AlertRepository(runtime.storage).get('alert-1'))
                    repo = OutboxRepository(runtime.storage)
                    self.assertEqual(len(repo.query_metadata(network_scope='lab')), 2)
                    self.assertIsNone(repo.get_cadence(network_scope='lab', destination='telegram-v1'))
                    with runtime.storage.transaction() as connection:
                        self.assertEqual(connection.execute('SELECT COUNT(*) AS total FROM notification_deliveries').fetchone()['total'], 0)
                    immediate.assert_not_called(); transport.assert_not_called()
                finally:runtime.stop()

    def test_runtime_default_mode_preserves_immediate_fixture_sending_without_queue_admission(self):
        from tests.test_outbox_models import snapshot
        from services.storage import OutboxRepository
        provider = RecordingProvider(); real_manager = NotificationManager
        with tempfile.TemporaryDirectory() as directory:
            environment = dict(ZTE_ROUTER_URL='http://router.invalid', ZTE_USERNAME='fixture', ZTE_PASSWORD='fixture',
                SENTINEL_STORAGE_BACKEND='sqlite', SENTINEL_DATABASE_PATH=str(Path(directory) / 'immediate.db'), SENTINEL_NETWORK_SCOPE='lab',
                SENTINEL_OFFLINE_NOTIFY_DELAY_SECONDS='0')
            with patch.dict(os.environ, environment, clear=True), patch('scripts.sentinel.ZTEH3601PClient'), \
                 patch('scripts.sentinel.NotificationManager', side_effect=lambda **kwargs: real_manager([provider], **kwargs)), \
                 patch.object(real_manager, 'add_from_environment'), patch('scripts.sentinel.QueuedNotificationManager') as queued:
                runtime = create_runtime()
                try:
                    result = runtime.alert_engine.notification_manager.notify(snapshot().to_alert())
                    self.assertEqual(result, {'recording': True}); self.assertEqual(len(provider.alerts), 1)
                    self.assertEqual(OutboxRepository(runtime.storage).query_metadata(network_scope='lab'), [])
                    queued.assert_not_called()
                finally:runtime.stop()


if __name__ == "__main__":
    unittest.main()
