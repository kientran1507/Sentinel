import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from scripts.sentinel import run_poll_housekeeping
from services.events import SecurityEvent, SecurityEventType
from services.storage import SecurityEventRepository, SQLiteStorage
from services.storage.router_retention import RouterObservationRetention, retention_days_from_environment

NOW = datetime(2026, 12, 12, tzinfo=timezone.utc)


class RouterRetentionTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, directory, ignore_errors=True)
        self.storage = SQLiteStorage(Path(directory) / "retention.db")
        self.storage.initialize()
        self.addCleanup(self.storage.close)
        self.events = SecurityEventRepository(self.storage)

    def save(self, event_id, source, days_old, event_type=SecurityEventType.DHCP_OBSERVATION, collector="zte",
             scope="default"):
        self.events.save(SecurityEvent(event_type, source, "fixture", NOW - timedelta(days=days_old),
                                       event_id=event_id, collector=collector, network_scope=scope))

    def remaining(self):
        with self.storage.transaction() as connection:
            return sorted(row["event_id"] for row in connection.execute("SELECT event_id FROM security_events"))

    def test_removes_only_old_router_observations_and_keeps_cited_evidence(self):
        self.save("old-dhcp", "zte_dhcp", 40)
        self.save("old-mesh", "zte_mesh", 40, SecurityEventType.MESH_OBSERVATION)
        self.save("cited-dhcp", "zte_dhcp", 40)
        self.save("new-dhcp", "zte_dhcp", 5)
        self.save("old-other-collector", "zte_dhcp", 40, collector="lab-zte")
        self.save("old-other-scope", "zte_dhcp", 40, scope="lab")
        self.save("old-health", "zte_monitor", 40, SecurityEventType.COLLECTOR_ERROR)
        with self.storage.transaction() as connection:
            connection.execute(
                "INSERT INTO detection_findings (finding_id, rule_id, network_scope, last_seen, payload) "
                "VALUES ('f-1', 'ASSET-001', 'default', ?, '{}')", (NOW.isoformat(),))
            connection.execute("INSERT INTO detection_evidence (finding_id, event_id) VALUES ('f-1', 'cited-dhcp')")
        clock = [0.0]
        retention = RouterObservationRetention(self.storage, network_scope="default", days=30,
                                               clock=lambda: clock[0], now=lambda: NOW)
        self.assertEqual(retention.run_if_due(), 2)
        self.assertEqual(self.remaining(), ["cited-dhcp", "new-dhcp", "old-health", "old-other-collector",
                                            "old-other-scope"])
        self.save("old-dhcp-2", "zte_dhcp", 40)
        clock[0] = 3599
        self.assertEqual(retention.run_if_due(), 0)
        clock[0] = 3600
        self.assertEqual(retention.run_if_due(), 1)
        self.assertEqual(retention.deleted_total, 3)

    def test_disabled_by_default(self):
        self.save("old-dhcp", "zte_dhcp", 400)
        retention = RouterObservationRetention(self.storage, network_scope="default")
        self.assertFalse(retention.enabled)
        self.assertEqual(retention.run_if_due(), 0)
        self.assertEqual(self.remaining(), ["old-dhcp"])

    def test_large_backlog_is_cleared_in_bounded_batches(self):
        for index in range(1200):
            self.save(f"old-{index:04d}", "zte_dhcp", 40)
        retention = RouterObservationRetention(self.storage, network_scope="default", days=30, max_batches=2,
                                               now=lambda: NOW)
        self.assertEqual(retention.run_if_due(), 1000)
        self.assertEqual(len(self.remaining()), 200)

    def test_environment(self):
        self.assertEqual(retention_days_from_environment({}), 0)
        self.assertEqual(retention_days_from_environment({"SENTINEL_ROUTER_OBSERVATION_RETENTION_DAYS": "90"}), 90)
        for bad in ("-1", "3651", "ninety"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                retention_days_from_environment({"SENTINEL_ROUTER_OBSERVATION_RETENTION_DAYS": bad})

    def test_housekeeping_isolates_task_failures(self):
        calls = []

        def broken():
            raise RuntimeError("boom")

        with patch("scripts.sentinel.logger") as logger:
            run_poll_housekeeping(broken, lambda: calls.append("ran"))
        self.assertEqual(calls, ["ran"])
        logger.error.assert_called_once()


if __name__ == "__main__":
    unittest.main()
