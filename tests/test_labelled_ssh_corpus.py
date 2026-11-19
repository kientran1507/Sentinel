"""Hand-labelled raw-record composition; not a live source or accuracy estimate."""
import json
import unittest
from pathlib import Path

from services.storage import DetectionRepository, RuntimePersistence, SecurityEventRepository
from services.telemetry.host import collect_host
from tests.test_integration_quality_followup import database_snapshot, temporary_storage


class TestLabelledSSHCorpus(unittest.TestCase):
    def test_labelled_raw_records_reach_expected_findings_without_loss_or_replay_drift(self):
        path = Path(__file__).with_name("fixtures") / "labelled-ssh-policy-corpus.json"
        corpus = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(corpus["schema_version"], 1)
        self.assertEqual(len(corpus["scenarios"]), 9)
        for scenario in corpus["scenarios"]:
            with self.subTest(scenario=scenario["name"]), temporary_storage() as storage:
                raw = "\n".join(
                    json.dumps(record) if isinstance(record, dict) else record
                    for record in scenario["records"]
                )
                commands = []

                def fixture_runner(arguments):
                    commands.append(arguments)
                    return raw

                report = collect_host(
                    "ssh", scope=corpus["network_scope"], collector=corpus["collector"],
                    host_ip=corpus["target_ip"], ssh_port=corpus["target_port"],
                    runner=fixture_runner,
                )
                expected = scenario["expected"]
                self.assertEqual(
                    (report.status, len(report.events), report.ignored, report.rejected),
                    (expected["status"], expected["event_count"], expected["ignored"], expected["rejected"]),
                )
                self.assertEqual(len(report.events) + report.ignored + report.rejected, len(scenario["records"]))
                self.assertEqual(len(commands), 1)
                self.assertEqual(commands[0][0], "journalctl")
                self.assertIn("--unit=ssh.service", commands[0])
                self.assertNotIn("fixture-private-canary", json.dumps(report.to_dict()))

                persistence = RuntimePersistence(storage, network_scope=corpus["network_scope"])
                canonical = {}
                for event in report.events:
                    self.assertEqual(event.network_scope, corpus["network_scope"])
                    self.assertEqual(event.collector, corpus["collector"])
                    self.assertEqual(
                        (event.destination_endpoint.ip_address, event.destination_endpoint.port),
                        (corpus["target_ip"], corpus["target_port"]),
                    )
                    canonical[event.event_id] = event.to_dict()
                    persistence.ingest_security_event(event)
                stored = SecurityEventRepository(storage).query(network_scope=corpus["network_scope"])
                self.assertEqual({event.event_id: event.to_dict() for event in stored}, canonical)
                findings = DetectionRepository(storage).query(network_scope=corpus["network_scope"])
                self.assertEqual(sorted(finding.rule_id for finding in findings), sorted(expected["rule_ids"]))
                for finding in findings:
                    self.assertEqual(len(finding.event_ids), expected["evidence_per_rule"][finding.rule_id])
                    evidence = persistence.findings.list_evidence(finding.finding_id, network_scope=corpus["network_scope"])
                    self.assertEqual({event_id for event_id, _ in evidence}, set(finding.event_ids))
                    for event_id, event in evidence:
                        self.assertIsNotNone(event)
                        self.assertEqual(event.to_dict(), canonical[event_id])
                before = database_snapshot(storage)
                storage.close()
                storage.initialize()
                persistence = RuntimePersistence(storage, network_scope=corpus["network_scope"])
                for event in report.events:
                    persistence.ingest_security_event(event)
                self.assertEqual(database_snapshot(storage), before)


if __name__ == "__main__":
    unittest.main()
