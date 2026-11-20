"""Offline restore rehearsal with synthetic evidence and a pending notification."""
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from services.discovery.models import DiscoveredDevice
from services.events import SecurityEventType
from services.storage import RuntimePersistence, SQLiteStorage
from tests.test_activity_detection import activity
from tests.test_outbox_models import NOW, snapshot


def seed_restore_fixture(storage):
    state = RuntimePersistence(storage, network_scope="lab")
    device = DiscoveredDevice("192.0.2.18", "02:00:00:00:00:18", "restore-fixture", discovered_at=NOW)
    state.persist_devices([device])
    event = activity("restore-evidence", kind=SecurityEventType.ACCESS_DENIED, timestamp=NOW,
                     metadata={"transport": "tcp", "policy_id": "fixture"})
    state.ingest_security_event(event)
    finding, = state.findings.query(rule_id="NET-003", network_scope="lab")
    actor = dict(network_scope="lab", actor_platform="telegram", actor_id="10")
    incident = state.incidents.create(case_key="restore", title="Restore fixture", created_at=NOW, **actor)
    state.incidents.link_finding(incident.incident_id, finding.finding_id, reason="fixture", timestamp=NOW, **actor)
    job = state.outbox.enqueue(network_scope="lab", destination="fixture", provider="telegram",
                               snapshot=snapshot(), created_at=NOW)
    return device.mac_address, finding.finding_id, incident.incident_id, job.job_id


def restored_state(storage, identities):
    mac, finding, incident, job = identities
    state = RuntimePersistence(storage, network_scope="lab")
    return (state.assets.get_by_mac(mac), state.findings.get(finding),
            state.findings.list_evidence(finding, network_scope="lab"),
            state.incidents.timeline(incident, network_scope="lab"),
            state.outbox.get(job, network_scope="lab"))


class TestRestoreRehearsal(unittest.TestCase):
    def test_restore_preserves_inventory_evidence_timeline_and_queued_work(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "original.sqlite"
            restored = Path(directory) / "restored.sqlite"
            with closing(SQLiteStorage(source)) as storage:
                storage.initialize()
                ids = seed_restore_fixture(storage)
                expected = restored_state(storage, ids)
            with closing(sqlite3.connect(source)) as reader, closing(sqlite3.connect(restored)) as writer:
                reader.backup(writer)
                self.assertEqual(writer.execute("PRAGMA integrity_check").fetchall(), [("ok",)])
                self.assertEqual(writer.execute("PRAGMA foreign_key_check").fetchall(), [])
            with closing(SQLiteStorage(restored)) as storage:
                storage.initialize()
                observed = restored_state(storage, ids)
                self.assertEqual(observed, expected)
                self.assertEqual(observed[0].hostname, "restore-fixture")
                self.assertEqual(observed[1].rule_id, "NET-003")
                self.assertEqual([record.event_id for _, record in observed[2]], ["restore-evidence"])
                self.assertEqual(len(observed[3]), 2)
                self.assertEqual((observed[4].status.value, observed[4].attempt_count), ("queued", 0))
