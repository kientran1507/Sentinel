"""Malformed journal JSON must not discard other records in the same batch."""
import json
import sys
import unittest
from pathlib import Path

from services.telemetry.host import collect_host


class TestHostJSONIsolation(unittest.TestCase):
    def test_deep_invalid_record_is_rejected_without_discarding_valid_batch(self):
        path = Path(__file__).with_name("fixtures") / "labelled-ssh-policy-corpus.json"
        corpus = json.loads(path.read_text(encoding="utf-8"))
        case = next(case for case in corpus["scenarios"] if case["name"] == "five_same_source_failures")
        valid = [json.dumps(record) for record in case["records"]]
        depth = sys.getrecursionlimit() + 100
        self.assertLess(depth, 10000, "bounded test requires a normal interpreter recursion limit")
        nested = "[" * depth + "0" + "]" * depth

        def collect(lines):
            return collect_host("ssh", scope=corpus["network_scope"], collector=corpus["collector"],
                                host_ip=corpus["target_ip"], ssh_port=corpus["target_port"],
                                runner=lambda arguments: "\n".join(lines))

        control = collect(valid)
        expected = {event.event_id: event.to_dict() for event in control.events}
        self.assertEqual((control.status, len(expected)), ("available", 5))
        for position in (0, 2, 5):
            with self.subTest(position=position):
                mixed = valid[:position] + [nested] + valid[position:]
                result = collect(mixed)
                self.assertEqual((result.status, result.reason, result.ignored, result.rejected),
                                 ("partial", "invalid_records", 0, 1))
                self.assertEqual({event.event_id: event.to_dict() for event in result.events}, expected)
                self.assertEqual(len(result.events) + result.ignored + result.rejected, 6)


if __name__ == "__main__":
    unittest.main()
