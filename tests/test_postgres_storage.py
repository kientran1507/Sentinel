"""PostgreSQL integration tests isolated in a fresh schema per test."""
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from threading import Event
from time import monotonic
from unittest.mock import patch
from uuid import uuid4

from services.alerting.engine import AlertEngine
from services.commands.handler import CommandHandler
from services.discovery.device_registry import DeviceRegistry
from services.discovery.models import DeviceEvent, DeviceEventType, DiscoveredDevice, ZTEDevice
from services.storage import AssetRepository, HistoryService, PersistingCollector, PostgreSQLStorage, RuntimePersistence
from services.storage.base import StorageInitializationError
from services.storage.migrations import MIGRATIONS, Migration
from tests.test_inventory_acceptance import InventoryAcceptanceContract
from tests.test_security_event_repository import SecurityEventRepositoryContract
from tests.test_security_event_ingestion import SecurityEventIngestionContract
from tests.test_discovery_events import DiscoveryEventIngestionContract
from tests.test_router_events import RouterEventIngestionContract
from tests.test_collector_health import CollectorHealthIngestionContract
from tests.test_detection import DetectionRepositoryContract, DetectionIngestionContract
from tests.test_findings_commands import FindingsCommandContract
from tests.test_activity_detection import ActivityDetectionContract
from tests.test_host_telemetry import HostTelemetryContract
from tests.test_host_monitor import HostMonitorContract
from tests.test_finding_acknowledgements import AcknowledgementRepositoryContract
from tests.test_incidents import IncidentRepositoryContract
from tests.test_incident_commands import IncidentCommandsContract
from tests.test_deliveries import DeliveryRepositoryContract
from tests.test_delivery_commands import DeliveryCommandsContract
from tests.test_outbox import OutboxContract
from tests.test_admission import AdmissionContract
from tests.test_outbox_inspection import OutboxInspectionContract, OutboxInspectionCommandsContract
from tests.test_presence_cooldown import PresenceCooldownContract
from tests.test_dispatch_cadence import DispatchCadenceContract
from tests.test_queue_intake import QueueIntakeContract
from tests.test_remote_delivery import RemoteDeliveryContract
from tests.test_refactor_regressions import SnapshotSerializationContract
from tests.test_detection_acceptance import DetectionAcceptanceContract
from tests.test_recovery_acceptance import RecoveryAcceptanceContract
from tests.test_activity_evaluation import ActivityEvaluationContract


TEST_DATABASE_URL = os.getenv("SENTINEL_TEST_DATABASE_URL")


class TestPostgreSQLStorage(InventoryAcceptanceContract, SecurityEventRepositoryContract, SecurityEventIngestionContract, DiscoveryEventIngestionContract, RouterEventIngestionContract, CollectorHealthIngestionContract, DetectionRepositoryContract, DetectionIngestionContract, FindingsCommandContract, ActivityDetectionContract, HostTelemetryContract, HostMonitorContract, AcknowledgementRepositoryContract, IncidentRepositoryContract, IncidentCommandsContract, DeliveryRepositoryContract, DeliveryCommandsContract, OutboxContract, AdmissionContract, OutboxInspectionContract, OutboxInspectionCommandsContract, PresenceCooldownContract, DispatchCadenceContract, QueueIntakeContract, RemoteDeliveryContract, SnapshotSerializationContract, DetectionAcceptanceContract, RecoveryAcceptanceContract, ActivityEvaluationContract, unittest.TestCase):
    def setUp(self):
        if not TEST_DATABASE_URL:
            self.skipTest("SENTINEL_TEST_DATABASE_URL is not configured")
        import psycopg
        from psycopg import sql
        from psycopg.conninfo import make_conninfo

        self.admin = psycopg.connect(TEST_DATABASE_URL, autocommit=True, connect_timeout=5)
        self.addCleanup(self.admin.close)
        self.schema = "sentinel_test_" + uuid4().hex
        self.admin.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(self.schema)))
        self.addCleanup(self.admin.execute, sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(self.schema)))
        self.storage = PostgreSQLStorage(make_conninfo(
            TEST_DATABASE_URL, options=f"-csearch_path={self.schema}", connect_timeout=5,
        ))
        self.addCleanup(self.storage.close)
        self.storage.initialize()
        self.repository = AssetRepository(self.storage, network_scope="test", vendor_lookup=lambda mac: None)

    def device(self, mac="02:11:22:33:44:55", ip="198.51.100.10", hostname="sensor"):
        return DiscoveredDevice(
            ip, mac_address=mac, hostname=hostname, discovery_source="arp",
            discovered_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        )

    def snapshot(self):
        with self.storage.transaction() as connection:
            return {
                table: connection.execute(f"SELECT * FROM {table} ORDER BY 1").fetchall()
                for table in ("assets", "asset_addresses", "asset_observations", "asset_address_assignments")
            }

    def independent_storage(self, lock_timeout=5000):
        from psycopg.conninfo import make_conninfo
        other_storage = PostgreSQLStorage(make_conninfo(
            self.storage.database_url,
            options=f"-csearch_path={self.schema} -clock_timeout={lock_timeout} -cstatement_timeout=10000",
        ))
        self.addCleanup(other_storage.close)
        other_storage.initialize()
        return other_storage

    def overlapping_observations(self, first, second, *, first_metadata=None, second_metadata=None, fail_first=False):
        """Pause one writer after lookup while an independent connection tries."""
        other_storage = self.independent_storage()
        other = AssetRepository(other_storage, network_scope="test", vendor_lookup=lambda mac: None)
        other_pid = other_storage._connection.info.backend_pid
        ready, release = Event(), Event()
        upsert = self.repository._upsert

        def paused_upsert(connection, asset):
            ready.set()
            if not release.wait(timeout=10):
                raise TimeoutError("writer was not released")
            stored = upsert(connection, asset)
            if fail_first:
                raise ValueError("injected writer failure")
            return stored

        with patch.object(self.repository, "_upsert", side_effect=paused_upsert):
            with ThreadPoolExecutor(max_workers=2) as executor:
                left = executor.submit(self.repository.record_observation, first, metadata=first_metadata)
                try:
                    self.assertTrue(ready.wait(timeout=5), "first writer did not reach upsert")
                    right = executor.submit(other.record_observation, second, metadata=second_metadata)
                    deadline = monotonic() + 5
                    while not right.done():
                        blocked = self.admin.execute(
                            "SELECT cardinality(pg_blocking_pids(%s))", (other_pid,),
                        ).fetchone()[0]
                        if blocked:
                            break
                        if monotonic() >= deadline:
                            self.fail("second writer neither completed nor waited on the first")
                        release.wait(timeout=0.01)
                finally:
                    release.set()
                if fail_first:
                    with self.assertRaisesRegex(ValueError, "injected writer failure"):
                        left.result(timeout=10)
                    first_result = None
                else:
                    first_result = left.result(timeout=10)
                return first_result, right.result(timeout=10)

    def test_independent_connections_reconcile_duplicate_discovery(self):
        first, second = self.overlapping_observations(self.device(), self.device())
        self.assertEqual(first.asset_id, second.asset_id)
        self.assertTrue(all(len(rows) == 1 for rows in self.snapshot().values()))

    def test_independent_connections_preserve_both_addresses_for_same_mac(self):
        first, second = self.overlapping_observations(self.device(), self.device(ip="198.51.100.11"))
        self.assertEqual(first.asset_id, second.asset_id)
        rows = self.snapshot()
        self.assertEqual(len(rows["assets"]), 1)
        self.assertEqual(len(rows["asset_addresses"]), 2)
        self.assertEqual(len(rows["asset_observations"]), 2)

    def test_independent_connections_keep_conflicting_macs_separate(self):
        first, second = self.overlapping_observations(self.device(), self.device(mac="02:11:22:33:44:56"))
        self.assertNotEqual(first.asset_id, second.asset_id)
        self.assertEqual(self.repository.get_by_ip("198.51.100.10").asset_id, second.asset_id)
        rows = self.snapshot()
        self.assertEqual(len(rows["assets"]), 2)
        self.assertEqual(sum(row["assignment_ended"] is None for row in rows["asset_addresses"]), 1)

    def test_independent_promotions_do_not_replace_established_mac(self):
        provisional = self.repository.record_observation(self.device(mac=None))
        first, second = self.overlapping_observations(self.device(), self.device(mac="02:11:22:33:44:56"))
        self.assertEqual(first.asset_id, provisional.asset_id)
        self.assertNotEqual(first.asset_id, second.asset_id)
        self.assertEqual(self.repository.get_by_id(first.asset_id).mac_address, first.mac_address)
        self.assertEqual(self.repository.get_by_id(second.asset_id).mac_address, second.mac_address)

    def test_independent_updates_preserve_merged_metadata(self):
        self.repository.record_observation(self.device())
        first, second = self.overlapping_observations(
            self.device(), self.device(), first_metadata={"left": 1}, second_metadata={"right": 2},
        )
        asset = self.repository.get_by_id(first.asset_id)
        self.assertEqual(first.asset_id, second.asset_id)
        self.assertEqual(asset.metadata["left"], 1)
        self.assertEqual(asset.metadata["right"], 2)

    def test_waiting_writer_continues_after_rollback(self):
        _, second = self.overlapping_observations(self.device(), self.device(), fail_first=True)
        self.assertEqual(self.repository.get_by_mac(second.mac_address).asset_id, second.asset_id)
        self.assertTrue(all(len(rows) == 1 for rows in self.snapshot().values()))

    def test_lock_timeout_rolls_back_waiter_and_allows_retry(self):
        import psycopg
        other_storage = self.independent_storage(lock_timeout=100)
        other = AssetRepository(other_storage, network_scope="test", vendor_lookup=lambda mac: None)
        with ThreadPoolExecutor(max_workers=1) as executor:
            with self.storage.inventory_transaction():
                waiting = executor.submit(other.record_observation, self.device())
                with self.assertRaises(psycopg.errors.LockNotAvailable):
                    waiting.result(timeout=5)
        self.assertTrue(all(not rows for rows in self.snapshot().values()))
        asset = other.record_observation(self.device())
        self.assertEqual(self.repository.get_by_mac(asset.mac_address).asset_id, asset.asset_id)

    def test_default_lock_timeout_is_transaction_local(self):
        before = self.storage._connection.execute("SHOW lock_timeout").fetchone()["lock_timeout"]
        self.storage._connection.commit()
        with self.storage.inventory_transaction() as connection:
            during = connection.execute("SHOW lock_timeout").fetchone()["lock_timeout"]
        with self.storage.transaction() as connection:
            after = connection.execute("SHOW lock_timeout").fetchone()["lock_timeout"]
        self.assertEqual(during, "5s" if before == "0" else before)
        self.assertEqual(after, before)

    def test_migrations_initialize_and_observations_are_idempotent(self):
        device = self.device()
        first = self.repository.record_observation(device)
        second = self.repository.record_observation(device)
        self.assertEqual(first.asset_id, second.asset_id)
        self.assertTrue(all(len(rows) == 1 for rows in self.snapshot().values()))
        self.storage.initialize()
        self.storage.close()
        self.storage.initialize()
        with self.storage.transaction() as connection:
            row = connection.execute("SELECT schema_version FROM storage_metadata WHERE id = 1").fetchone()
        self.assertEqual(row["schema_version"], MIGRATIONS[-1].version)
        self.assertEqual(self.repository.get_by_mac(device.mac_address).asset_id, first.asset_id)

    def test_failed_migration_rolls_back_schema_and_version(self):
        import psycopg
        failing = Migration(MIGRATIONS[-1].version + 1, "rollback probe", (
            "CREATE TABLE migration_probe (value TEXT)", "INVALID MIGRATION STATEMENT",
        ))
        self.storage.close()
        with patch("services.storage.migrations.MIGRATIONS", MIGRATIONS + (failing,)):
            with self.assertRaises(StorageInitializationError):
                self.storage.initialize()
        self.assertFalse(self.storage.is_initialized)
        self.storage.initialize()
        with self.storage.transaction() as connection:
            version = connection.execute("SELECT schema_version FROM storage_metadata WHERE id = 1").fetchone()
            self.assertEqual(version["schema_version"], MIGRATIONS[-1].version)
        with self.assertRaises(psycopg.errors.UndefinedTable):
            with self.storage.transaction() as connection:
                connection.execute("SELECT * FROM migration_probe")

    def test_newer_schema_is_rejected_and_connection_can_recover(self):
        asset = self.repository.record_observation(self.device())
        with self.storage.transaction() as connection:
            connection.execute("UPDATE storage_metadata SET schema_version = ?", (MIGRATIONS[-1].version + 1,))
        before = self.snapshot()
        self.storage.close()
        for _ in range(2):
            with self.assertRaisesRegex(StorageInitializationError, "exceeds supported version"):
                self.storage.initialize()
            self.assertFalse(self.storage.is_initialized)
        version = self.admin.execute(f"SELECT schema_version FROM {self.schema}.storage_metadata").fetchone()[0]
        self.assertEqual(version, MIGRATIONS[-1].version + 1)
        self.admin.execute(f"UPDATE {self.schema}.storage_metadata SET schema_version = %s", (MIGRATIONS[-1].version,))
        self.storage.initialize()
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.repository.get_by_mac(asset.mac_address).asset_id, asset.asset_id)

    def test_upgrade_applies_once_and_preserves_inventory(self):
        first = self.repository.record_observation(self.device())
        upgrade = Migration(MIGRATIONS[-1].version + 1, "upgrade probe", (
            "CREATE TABLE migration_probe (value TEXT)",
            "INSERT INTO migration_probe VALUES ('applied')",
        ))
        with patch("services.storage.migrations.MIGRATIONS", MIGRATIONS + (upgrade,)):
            for _ in range(2):
                self.storage.close()
                self.storage.initialize()
            with self.storage.transaction() as connection:
                self.assertEqual(len(connection.execute("SELECT * FROM migration_probe").fetchall()), 1)
        self.assertEqual(self.repository.get_by_mac(first.mac_address).asset_id, first.asset_id)

    def test_failed_observation_rolls_back_reassignment_and_recovers(self):
        import psycopg
        first = self.repository.record_observation(self.device())
        before = self.snapshot()
        with self.storage.transaction() as connection:
            connection.execute("""ALTER TABLE asset_observations ADD CONSTRAINT reject_other_mac
                CHECK (normalized_mac_address IS NULL OR normalized_mac_address = '02:11:22:33:44:55')""")
        with self.assertRaises(psycopg.errors.CheckViolation):
            self.repository.record_observation(self.device(mac="02:11:22:33:44:56"))
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.repository.get_by_ip("198.51.100.10").asset_id, first.asset_id)
        with self.storage.transaction() as connection:
            connection.execute("ALTER TABLE asset_observations DROP CONSTRAINT reject_other_mac")
        second = self.repository.record_observation(self.device(mac="02:11:22:33:44:56"))
        self.assertNotEqual(first.asset_id, second.asset_id)
        self.assertEqual(self.repository.get_by_ip("198.51.100.10").asset_id, second.asset_id)

    def test_failed_commit_rolls_back_and_connection_is_reusable(self):
        import psycopg
        with self.storage.transaction() as connection:
            connection.execute("""CREATE TABLE deferred_probe (
                asset_id TEXT REFERENCES assets(asset_id) DEFERRABLE INITIALLY DEFERRED)""")
        with self.assertRaises(psycopg.errors.ForeignKeyViolation):
            with self.storage.transaction() as connection:
                connection.execute("INSERT INTO deferred_probe VALUES ('missing')")
        with self.storage.transaction() as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) AS count FROM deferred_probe").fetchone()["count"], 0)
        self.repository.record_observation(self.device())

    def test_provisional_promotion_preserves_id_after_ip_change(self):
        first = self.repository.record_observation(self.device(mac=None))
        promoted = self.repository.record_observation(self.device())
        changed = self.repository.record_observation(self.device(ip="198.51.100.11"))
        self.assertEqual(first.asset_id, promoted.asset_id)
        self.assertEqual(first.asset_id, changed.asset_id)
        self.assertFalse(changed.is_provisional)
        self.assertEqual(len(self.repository.list_addresses(first.asset_id)), 2)

    def test_event_and_alert_history_filters_survive_restart(self):
        persistence = RuntimePersistence(self.storage, network_scope="test")
        event = DeviceEvent(
            DeviceEventType.DEVICE_OFFLINE, "02:11:22:33:44:55",
            ip_address="198.51.100.10", event_id="postgres-event",
        )
        alert = AlertEngine().handle_event(event)
        persistence.events.save(event)
        persistence.alerts.save(alert)
        persistence.events.save(event)
        persistence.alerts.save(alert)
        self.storage.close()
        self.storage.initialize()
        history = HistoryService(persistence.events, persistence.alerts)
        self.assertEqual([item.event_id for item in history.events_for_device(event.ip_address)], [event.event_id])
        self.assertEqual([item.alert_id for item in history.alerts_for_device(event.ip_address)], [alert.alert_id])
        self.assertEqual(len(persistence.alerts.list_for_device(ip_address=event.ip_address)), 1)

    def inventory_command(self, registry=None):
        return CommandHandler(
            registry if registry is not None else DeviceRegistry(), asset_repository=self.repository,
            allowed_users={"telegram": {"10"}},
        )

    def test_devices_after_restart_uses_unknown_until_live_match(self):
        asset = self.repository.record_observation(self.device())
        self.storage.close()
        self.storage.initialize()
        registry = DeviceRegistry()
        handler = self.inventory_command(registry)
        response = handler.handle("/devices", platform="telegram", user_id="10")
        self.assertTrue(response.ok)
        self.assertEqual(response.data["total"], 1)
        self.assertEqual(response.data["unknown"], 1)
        self.assertEqual(response.data["devices"][0]["ip"], "198.51.100.10")
        self.assertEqual(registry.get_all(), [])
        self.assertEqual(registry.consecutive_success, {})
        self.assertEqual(registry.consecutive_missed, {})
        registry.upsert(ZTEDevice(
            mac_address=asset.mac_address, ip_address="198.51.100.20", hostname="live", status="offline",
        ))
        response = handler.handle("/devices", platform="telegram", user_id="10")
        self.assertTrue(response.ok)
        self.assertEqual(response.data["offline"], 1)
        self.assertEqual(response.data["unknown"], 0)
        self.assertEqual(response.data["devices"][0]["ip"], "198.51.100.20")
        self.assertEqual(response.data["devices"][0]["hostname"], "live")
        self.assertEqual(self.repository.get_by_mac(asset.mac_address).asset_id, asset.asset_id)
        self.assertEqual(self.repository.list_addresses(asset.asset_id)[0].ip_address, "198.51.100.10")

    def test_devices_closed_storage_falls_back_and_recovers_after_reopen(self):
        self.repository.record_observation(self.device())
        registry = DeviceRegistry()
        registry.upsert(ZTEDevice(mac_address="02:11:22:33:44:56", ip_address="198.51.100.11", status="online"))
        handler = self.inventory_command(registry)
        self.storage.close()
        with self.assertLogs("services.commands.handler", level="ERROR"):
            response = handler.handle("/devices", platform="telegram", user_id="10")
        self.assertTrue(response.ok)
        self.assertEqual(response.data["online"], 1)
        self.assertEqual(response.data["devices"][0]["ip"], "198.51.100.11")
        self.assertEqual(response.data["devices"][0]["vendor"], "Unknown")
        self.storage.initialize()
        response = handler.handle("/devices", platform="telegram", user_id="10")
        self.assertTrue(response.ok)
        self.assertEqual(response.data["unknown"], 1)
        self.assertEqual(response.data["total"], 1)
        self.assertEqual(response.data["devices"][0]["ip"], "198.51.100.10")

    def test_devices_address_query_failure_rolls_back_and_recovers(self):
        asset = self.repository.record_observation(self.device())
        registry = DeviceRegistry()
        registry.upsert(ZTEDevice(mac_address=asset.mac_address, ip_address="198.51.100.20", status="online"))
        handler = self.inventory_command(registry)
        with self.storage.transaction() as connection:
            connection.execute("ALTER TABLE asset_addresses RENAME TO unavailable_addresses")
        with self.assertLogs("services.commands.handler", level="ERROR"):
            response = handler.handle("/devices", platform="telegram", user_id="10")
        self.assertTrue(response.ok)
        self.assertEqual(response.data["online"], 1)
        self.assertEqual(response.data["devices"][0]["ip"], "198.51.100.20")
        with self.storage.transaction() as connection:
            connection.execute("ALTER TABLE unavailable_addresses RENAME TO asset_addresses")
        registry.remove(asset.mac_address)
        response = handler.handle("/devices", platform="telegram", user_id="10")
        self.assertTrue(response.ok)
        self.assertEqual(response.data["unknown"], 1)
        self.assertEqual(response.data["devices"][0]["ip"], "198.51.100.10")

    def test_version_one_upgrade_preserves_summary_and_seeds_history_once(self):
        first = self.repository.record_observation(self.device())
        with self.storage.transaction() as connection:
            connection.execute("DROP TABLE asset_address_assignments")
            connection.execute("UPDATE storage_metadata SET schema_version = 1")
        for _ in range(2):
            self.storage.close()
            self.storage.initialize()
        intervals = self.repository.addresses.list_assignments(first.asset_id)
        self.assertEqual(len(intervals), 1)
        self.assertEqual(intervals[0].ip_address, "198.51.100.10")
        self.assertEqual(self.repository.get_by_mac(first.mac_address).asset_id, first.asset_id)

    def test_failed_history_upgrade_preserves_version_one_inventory(self):
        first = self.repository.record_observation(self.device())
        with self.storage.transaction() as connection:
            connection.execute("DROP TABLE asset_address_assignments")
            connection.execute("UPDATE storage_metadata SET schema_version = 1")
        self.storage.close()
        broken = Migration(2, "failed history upgrade", MIGRATIONS[1].statements + ("INVALID SQL",))
        with patch("services.storage.migrations.MIGRATIONS", (MIGRATIONS[0], broken)):
            with self.assertRaises(StorageInitializationError):
                self.storage.initialize()
        version = self.admin.execute(f"SELECT schema_version FROM {self.schema}.storage_metadata").fetchone()[0]
        self.assertEqual(version, 1)
        self.assertIsNone(self.admin.execute("SELECT to_regclass(%s)", (self.schema + ".asset_address_assignments",)).fetchone()[0])
        self.storage.initialize()
        self.assertEqual(len(self.repository.addresses.list_assignments(first.asset_id)), 1)

    def test_disconnected_transaction_rolls_back_and_next_operation_reconnects(self):
        import psycopg
        first = self.repository.record_observation(self.device())
        with self.assertRaises(psycopg.Error):
            with self.storage.transaction() as connection:
                connection.execute("UPDATE assets SET hostname = 'uncommitted' WHERE asset_id = ?", (first.asset_id,))
                self.admin.execute("SELECT pg_terminate_backend(%s)", (self.storage._connection.info.backend_pid,))
                connection.execute("SELECT 1")
        self.assertFalse(self.storage.is_initialized)
        self.assertEqual(self.repository.get_by_id(first.asset_id).hostname, "sensor")
        self.assertTrue(self.storage.is_initialized)

    def test_disconnected_storage_does_not_stop_collection_and_later_poll_persists(self):
        from types import SimpleNamespace
        persistence = RuntimePersistence(self.storage)
        device = ZTEDevice(mac_address="02:11:22:33:44:55", ip_address="198.51.100.10")
        collector = PersistingCollector(SimpleNamespace(collect=lambda: [device]), persistence)
        self.admin.execute("SELECT pg_terminate_backend(%s)", (self.storage._connection.info.backend_pid,))
        with self.assertLogs("services.storage.runtime", level="ERROR"):
            self.assertEqual(collector.collect(), [device])
        self.assertEqual(collector.collect(), [device])
        self.assertEqual(len(persistence.assets.list()), 1)

    def test_version_two_upgrade_preserves_legacy_inventory_and_history(self):
        from services.storage import DeviceEventRepository
        first = self.repository.record_observation(self.device())
        legacy = DeviceEvent(DeviceEventType.DEVICE_OFFLINE, first.mac_address)
        DeviceEventRepository(self.storage).save(legacy)
        with self.storage.transaction() as connection:
            connection.execute("DROP TABLE security_events")
            connection.execute("UPDATE storage_metadata SET schema_version = 2")
        for _ in range(2):
            self.storage.close()
            self.storage.initialize()
        self.assertEqual(self.repository.get_by_mac(first.mac_address).asset_id, first.asset_id)
        self.assertIsNotNone(DeviceEventRepository(self.storage).get(legacy.event_id))
        self.assertEqual(self.security_events.query(), [])
        self.security_events.save(self.security_event())

    def test_failed_canonical_migration_preserves_version_two(self):
        with self.storage.transaction() as connection:
            connection.execute("DROP TABLE security_events")
            connection.execute("UPDATE storage_metadata SET schema_version = 2")
        self.storage.close()
        broken = Migration(3, "failed canonical migration", MIGRATIONS[2].statements + ("INVALID SQL",))
        with patch("services.storage.migrations.MIGRATIONS", MIGRATIONS[:2] + (broken,)):
            with self.assertRaises(StorageInitializationError):
                self.storage.initialize()
        version = self.admin.execute(f"SELECT schema_version FROM {self.schema}.storage_metadata").fetchone()[0]
        self.assertEqual(version, 2)
        self.assertIsNone(self.admin.execute("SELECT to_regclass(%s)", (self.schema + ".security_events",)).fetchone()[0])
        self.storage.initialize()
        self.security_events.save(self.security_event())

    def test_version_three_upgrade_preserves_canonical_history(self):
        event = self.security_event()
        self.security_events.save(event)
        with self.storage.transaction() as connection:
            connection.execute("DROP TABLE detection_acknowledgements")
            connection.execute("DROP TABLE detection_resolutions")
            connection.execute("DROP TABLE detection_evidence")
            connection.execute("DROP TABLE detection_findings")
            connection.execute("UPDATE storage_metadata SET schema_version = 3")
        for _ in range(2):
            self.storage.close()
            self.storage.initialize()
        self.assertEqual(self.security_events.get(event.event_id), event)
        self.assertEqual(self.detection_repository.query(), [])

    def test_failed_detection_migration_preserves_version_three(self):
        with self.storage.transaction() as connection:
            connection.execute("DROP TABLE detection_acknowledgements")
            connection.execute("DROP TABLE detection_resolutions")
            connection.execute("DROP TABLE detection_evidence")
            connection.execute("DROP TABLE detection_findings")
            connection.execute("UPDATE storage_metadata SET schema_version = 3")
        self.storage.close()
        broken = Migration(4, "failed detection upgrade", MIGRATIONS[3].statements + ("INVALID SQL",))
        with patch("services.storage.migrations.MIGRATIONS", MIGRATIONS[:3] + (broken,)):
            with self.assertRaises(StorageInitializationError):
                self.storage.initialize()
        version = self.admin.execute(f"SELECT schema_version FROM {self.schema}.storage_metadata").fetchone()[0]
        self.assertEqual(version, 3)
        self.assertIsNone(self.admin.execute("SELECT to_regclass(%s)", (self.schema + ".detection_findings",)).fetchone()[0])
        self.storage.initialize()
        self.assertEqual(self.detection_repository.query(), [])

    def test_audit_upgrade_preserves_existing_resolution_without_attribution(self):
        from tests.test_detection import finding, NOW
        value = finding()
        self.detection_repository.save_once(value)
        state = self.detection_repository.resolve(value.finding_id, resolved_at=NOW)
        with self.storage.transaction() as connection:
            connection.execute("DROP TABLE detection_resolutions")
            connection.execute("UPDATE storage_metadata SET schema_version = 4")
        self.storage.close()
        self.storage.initialize()
        self.assertEqual(self.detection_repository.get_state(value.finding_id), state)
        self.assertIsNone(self.detection_repository.get_resolution(value.finding_id, network_scope="lab"))

    def test_failed_audit_upgrade_rolls_back_version_four(self):
        with self.storage.transaction() as connection:
            connection.execute("DROP TABLE detection_resolutions")
            connection.execute("UPDATE storage_metadata SET schema_version = 4")
        self.storage.close()
        broken = Migration(5, "failed audit upgrade", MIGRATIONS[4].statements + ("INVALID SQL",))
        with patch("services.storage.migrations.MIGRATIONS", MIGRATIONS[:4] + (broken,)):
            with self.assertRaises(StorageInitializationError):
                self.storage.initialize()
        self.assertEqual(self.admin.execute(f"SELECT schema_version FROM {self.schema}.storage_metadata").fetchone()[0], 4)
        self.assertIsNone(self.admin.execute("SELECT to_regclass(%s)", (self.schema + ".detection_resolutions",)).fetchone()[0])
        self.storage.initialize()

    def test_acknowledgement_upgrade_preserves_schema_five_resolution(self):
        from tests.test_detection import finding, NOW
        value = finding()
        self.detection_repository.save_once(value)
        state = self.detection_repository.resolve(value.finding_id, resolved_at=NOW)
        with self.storage.transaction() as connection:
            connection.execute("DROP TABLE detection_acknowledgements")
            connection.execute("UPDATE storage_metadata SET schema_version = 5")
        self.storage.close()
        self.storage.initialize()
        self.assertEqual(self.detection_repository.get(value.finding_id), value)
        self.assertEqual(self.detection_repository.get_state(value.finding_id), state)
        self.assertIsNone(self.detection_repository.get_acknowledgement(value.finding_id, network_scope="lab"))

    def test_acknowledgement_failed_upgrade_rolls_back_version_five(self):
        with self.storage.transaction() as connection:
            connection.execute("DROP TABLE detection_acknowledgements")
            connection.execute("UPDATE storage_metadata SET schema_version = 5")
        self.storage.close()
        broken = Migration(6, "failed acknowledgement upgrade", MIGRATIONS[5].statements + ("INVALID SQL",))
        with patch("services.storage.migrations.MIGRATIONS", MIGRATIONS[:5] + (broken,)):
            with self.assertRaises(StorageInitializationError):
                self.storage.initialize()
        self.assertEqual(self.admin.execute(f"SELECT schema_version FROM {self.schema}.storage_metadata").fetchone()[0], 5)
        self.assertIsNone(self.admin.execute("SELECT to_regclass(%s)", (self.schema + ".detection_acknowledgements",)).fetchone()[0])
        self.storage.initialize()

    def previous_incident_schema(self):
        from tests.test_detection import finding, NOW
        value = finding()
        self.detection_repository.save_once(value)
        ack = self.detection_repository.acknowledge(value.finding_id, network_scope="lab", actor_platform="telegram",
                                                   actor_id="10", reason="Reviewed", acknowledged_at=NOW)
        with self.storage.transaction() as connection:
            for table in ("incident_findings", "incident_events", "incidents"):
                connection.execute("DROP TABLE " + table)
            connection.execute("UPDATE storage_metadata SET schema_version = 6")
        self.storage.close()
        return value, ack

    def test_incident_upgrade_preserves_schema_six_finding_and_acknowledgement(self):
        value, ack = self.previous_incident_schema()
        self.storage.initialize()
        self.assertEqual(self.detection_repository.get(value.finding_id), value)
        self.assertEqual(self.detection_repository.get_acknowledgement(value.finding_id, network_scope="lab"), ack)
        self.assertEqual(self.incident_repository.query(network_scope="lab"), [])

    def test_incident_failed_upgrade_rolls_back_version_six(self):
        value, ack = self.previous_incident_schema()
        broken = Migration(7, "failed incident upgrade", MIGRATIONS[6].statements + ("INVALID SQL",))
        with patch("services.storage.migrations.MIGRATIONS", MIGRATIONS[:6] + (broken,)):
            with self.assertRaises(StorageInitializationError):
                self.storage.initialize()
        self.assertEqual(self.admin.execute(f"SELECT schema_version FROM {self.schema}.storage_metadata").fetchone()[0], 6)
        self.assertIsNone(self.admin.execute("SELECT to_regclass(%s)", (self.schema + ".incidents",)).fetchone()[0])
        self.storage.initialize()
        self.assertEqual(self.detection_repository.get_acknowledgement(value.finding_id, network_scope="lab"), ack)

    def delivery_previous_schema(self):
        from services.alerting.engine import AlertEngine
        from services.discovery.models import DeviceEvent, DeviceEventType
        persistence = RuntimePersistence(self.storage, network_scope="lab")
        alert = AlertEngine().handle_event(DeviceEvent(DeviceEventType.DEVICE_OFFLINE, "02:11:22:33:44:55"))
        persistence.alerts.save(alert)
        case = self.create_incident()
        with self.storage.transaction() as connection:
            connection.execute("DROP TABLE notification_outbox_attempts")
            connection.execute("DROP TABLE notification_outbox")
            connection.execute("DROP TABLE notification_deliveries")
            connection.execute("UPDATE storage_metadata SET schema_version=7")
        self.storage.close()
        return alert, case

    def test_delivery_upgrade_preserves_schema_seven_alert_and_incident(self):
        alert, case = self.delivery_previous_schema()
        self.storage.initialize()
        persistence = RuntimePersistence(self.storage, network_scope="lab")
        self.assertEqual(persistence.alerts.get(alert.alert_id).to_dict(), alert.to_dict())
        self.assertEqual(self.incident_repository.get(case.incident_id, network_scope="lab"), case)
        self.assertEqual(self.delivery_repository.query(network_scope="lab"), [])

    def test_delivery_failed_upgrade_rolls_back_version_seven_and_recovers(self):
        alert, case = self.delivery_previous_schema()
        broken = Migration(8, "failed delivery upgrade", MIGRATIONS[7].statements + ("INVALID SQL",))
        with patch("services.storage.migrations.MIGRATIONS", MIGRATIONS[:7] + (broken,)):
            with self.assertRaises(StorageInitializationError):
                self.storage.initialize()
        self.assertEqual(self.admin.execute(f"SELECT schema_version FROM {self.schema}.storage_metadata").fetchone()[0], 7)
        self.assertIsNone(self.admin.execute("SELECT to_regclass(%s)", (self.schema + ".notification_deliveries",)).fetchone()[0])
        self.storage.initialize()
        self.assertEqual(self.incident_repository.get(case.incident_id, network_scope="lab"), case)

    def previous_outbox_schema(self):
        from services.storage import DeliveryRepository
        from tests.test_delivery_models import ATTEMPT, NOW
        value = DeliveryRepository(self.storage).start(attempt_id=ATTEMPT, network_scope="lab", alert_id="alert-1",
                                                      provider="telegram", started_at=NOW)
        with self.storage.transaction() as connection:
            connection.execute("DROP TABLE notification_outbox_attempts")
            connection.execute("DROP TABLE notification_outbox")
            connection.execute("UPDATE storage_metadata SET schema_version=8")
        self.storage.close()
        return value

    def test_outbox_upgrade_preserves_version_eight_history_without_dispatch_jobs(self):
        from services.storage import DeliveryRepository
        from tests.test_outbox_models import NOW
        value = self.previous_outbox_schema()
        self.storage.initialize()
        self.assertEqual(DeliveryRepository(self.storage).get(value.attempt_id, network_scope="lab"), value)
        self.assertEqual(self.outbox.due(network_scope="lab", now=NOW), [])

    def test_outbox_failed_upgrade_rolls_back_version_eight_and_recovers(self):
        from services.storage import DeliveryRepository
        value = self.previous_outbox_schema()
        broken = Migration(9, "failed outbox upgrade", MIGRATIONS[8].statements + ("INVALID SQL",))
        with patch("services.storage.migrations.MIGRATIONS", MIGRATIONS[:8] + (broken,)):
            with self.assertRaises(StorageInitializationError):
                self.storage.initialize()
        self.assertEqual(self.admin.execute(f"SELECT schema_version FROM {self.schema}.storage_metadata").fetchone()[0], 8)
        self.assertIsNone(self.admin.execute("SELECT to_regclass(%s)", (self.schema + ".notification_outbox",)).fetchone()[0])
        self.storage.initialize()
        self.assertEqual(DeliveryRepository(self.storage).get(value.attempt_id, network_scope="lab"), value)

    def previous_admission_schema(self):
        repository = self.admission_repository()
        job = self.admit_alert(repository).job
        with self.storage.transaction() as connection:
            connection.execute("DROP TABLE notification_remote_bindings")
            connection.execute("DROP TABLE notification_dispatch_cadence")
            connection.execute("DROP TABLE notification_admissions")
            connection.execute("DROP TABLE notification_admission_policies")
            connection.execute("UPDATE storage_metadata SET schema_version=9")
        self.storage.close()
        return job

    def test_admission_upgrade_preserves_version_nine_job_without_decision_backfill(self):
        job = self.previous_admission_schema()
        self.storage.initialize()
        repository = self.admission_repository()
        self.assertEqual(repository.get(job.job_id, network_scope="lab"), job)
        self.assertIsNone(repository.get_admission(job.job_id, network_scope="lab"))
        self.assertEqual(repository.admission_decisions(network_scope="lab"), [])

    def test_admission_failed_upgrade_rolls_back_version_nine_and_recovers(self):
        job = self.previous_admission_schema()
        broken = Migration(10, "failed admission upgrade", MIGRATIONS[9].statements + ("INVALID SQL",))
        with patch("services.storage.migrations.MIGRATIONS", MIGRATIONS[:9] + (broken,)):
            with self.assertRaises(StorageInitializationError):
                self.storage.initialize()
        self.assertEqual(self.admin.execute(f"SELECT schema_version FROM {self.schema}.storage_metadata").fetchone()[0], 9)
        self.assertIsNone(self.admin.execute("SELECT to_regclass(%s)", (self.schema + ".notification_admissions",)).fetchone()[0])
        self.storage.initialize()
        self.assertEqual(self.admission_repository().get(job.job_id, network_scope="lab"), job)

    def previous_inspection_schema(self):
        original = self.inspection_seed()
        with self.storage.transaction() as connection:
            for name in ("idx_outbox_scope_created", "idx_admissions_destination_time"):
                connection.execute("DROP INDEX " + name)
            connection.execute("UPDATE storage_metadata SET schema_version=10")
        self.storage.close()
        return original

    def test_outbox_inspection_index_upgrade_preserves_job_and_admission(self):
        from services.storage import OutboxRepository
        original = self.previous_inspection_schema()
        self.storage.initialize()
        repository = OutboxRepository(self.storage)
        self.assertEqual(repository.get(original.job.job_id, network_scope="lab"), original.job)
        self.assertEqual(repository.get_admission(original.job.job_id, network_scope="lab"), original.decision)

    def test_outbox_inspection_failed_index_upgrade_rolls_back_and_recovers(self):
        from services.storage import OutboxRepository
        original = self.previous_inspection_schema()
        broken = Migration(11, "failed inspection index upgrade", MIGRATIONS[10].statements + ("INVALID SQL",))
        with patch("services.storage.migrations.MIGRATIONS", MIGRATIONS[:10] + (broken,)):
            with self.assertRaises(StorageInitializationError):
                self.storage.initialize()
        self.assertEqual(self.admin.execute(f"SELECT schema_version FROM {self.schema}.storage_metadata").fetchone()[0], 10)
        self.assertIsNone(self.admin.execute("SELECT to_regclass(%s)", (self.schema + ".idx_outbox_scope_created",)).fetchone()[0])
        self.storage.initialize()
        self.assertEqual(OutboxRepository(self.storage).get(original.job.job_id, network_scope="lab"), original.job)

    def previous_presence_schema(self):
        original = self.presence_admit('preserved')
        with self.storage.transaction() as connection:
            connection.execute('DROP INDEX idx_admissions_group_time')
            connection.execute('UPDATE storage_metadata SET schema_version=11')
        self.storage.close()
        return original

    def test_presence_index_upgrade_preserves_original_job_and_decision(self):
        original = self.previous_presence_schema(); self.storage.initialize()
        repository = self.presence_repository()
        self.assertEqual(repository.get(original.job.job_id, network_scope='lab'), original.job)
        self.assertEqual(repository.get_admission(original.job.job_id, network_scope='lab'), original.decision)

    def test_presence_failed_index_upgrade_rolls_back_and_recovers(self):
        original = self.previous_presence_schema()
        broken = Migration(12, 'failed presence index upgrade', MIGRATIONS[11].statements + ('INVALID SQL',))
        with patch('services.storage.migrations.MIGRATIONS', MIGRATIONS[:11] + (broken,)):
            with self.assertRaises(StorageInitializationError):
                self.storage.initialize()
        self.assertEqual(self.admin.execute(f'SELECT schema_version FROM {self.schema}.storage_metadata').fetchone()[0], 11)
        self.assertIsNone(self.admin.execute('SELECT to_regclass(%s)', (self.schema + '.idx_admissions_group_time',)).fetchone()[0])
        self.storage.initialize()
        self.assertEqual(self.presence_repository().get(original.job.job_id, network_scope='lab'), original.job)

    def previous_cadence_schema(self):
        job = self.cadence_job()
        with self.storage.transaction() as connection:
            connection.execute('DROP TABLE notification_dispatch_cadence')
            connection.execute('UPDATE storage_metadata SET schema_version=12')
        self.storage.close(); return job

    def test_cadence_upgrade_preserves_jobs_without_configuring_policy(self):
        job = self.previous_cadence_schema(); self.storage.initialize(); repo = self.cadence_repository()
        self.assertEqual(repo.get(job.job_id, network_scope='lab'), job)
        self.assertIsNone(repo.get_cadence(network_scope='lab', destination='telegram-ops-v1'))

    def test_cadence_failed_upgrade_rolls_back_version_and_recovers(self):
        job = self.previous_cadence_schema()
        broken = Migration(13, 'failed cadence upgrade', MIGRATIONS[12].statements + ('INVALID SQL',))
        with patch('services.storage.migrations.MIGRATIONS', MIGRATIONS[:12] + (broken,)):
            with self.assertRaises(StorageInitializationError):self.storage.initialize()
        self.assertEqual(self.admin.execute(f'SELECT schema_version FROM {self.schema}.storage_metadata').fetchone()[0], 12)
        self.assertIsNone(self.admin.execute('SELECT to_regclass(%s)', (self.schema + '.notification_dispatch_cadence',)).fetchone()[0])
        self.storage.initialize(); self.assertEqual(self.cadence_repository().get(job.job_id, network_scope='lab'), job)

    def previous_remote_schema(self):
        job = self.remote_job()
        with self.storage.transaction() as connection:
            connection.execute('DROP TABLE notification_remote_bindings'); connection.execute('DROP TABLE notification_transport_limits')
            connection.execute('UPDATE storage_metadata SET schema_version=13')
        self.storage.close(); return job

    def test_remote_upgrade_preserves_jobs_without_pins_or_limits(self):
        job = self.previous_remote_schema(); self.storage.initialize(); repo = self.remote_repo()
        self.assertEqual(repo.get(job.job_id, network_scope='lab'), job)
        self.assertIsNone(repo.get_remote_binding(network_scope='lab', destination='telegram-v1'))
        self.assertEqual(self.remote_rows()['notification_transport_limits'], [])

    def test_remote_failed_upgrade_rolls_back_previous_schema_and_recovers(self):
        job = self.previous_remote_schema()
        broken = Migration(14, 'failed remote upgrade', MIGRATIONS[13].statements + ('INVALID SQL',))
        with patch('services.storage.migrations.MIGRATIONS', MIGRATIONS[:13] + (broken,)):
            with self.assertRaises(StorageInitializationError):self.storage.initialize()
        self.assertEqual(self.admin.execute(f'SELECT schema_version FROM {self.schema}.storage_metadata').fetchone()[0], 13)
        self.assertIsNone(self.admin.execute('SELECT to_regclass(%s)', (self.schema + '.notification_remote_bindings',)).fetchone()[0])
        self.storage.initialize(); self.assertEqual(self.remote_repo().get(job.job_id, network_scope='lab'), job)
