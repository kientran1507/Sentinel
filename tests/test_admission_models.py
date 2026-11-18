"""Severity, fixed-window and stable device grouping policy contracts."""
import unittest
from dataclasses import FrozenInstanceError, replace
from datetime import datetime, timedelta, timezone

from services.alerting.admission import AdmissionDecision, AdmissionPolicy, digest, fixed_window, group_key
from services.alerting.engine import Severity
from tests.test_outbox_models import NOW, snapshot


class TestAdmissionModels(unittest.TestCase):
    def test_admission_policy_bounds_roundtrip_and_severity_order(self):
        value = AdmissionPolicy(minimum_severity="WARNING")
        self.assertFalse(value.allows(Severity.INFO))
        self.assertTrue(value.allows(Severity.WARNING))
        self.assertTrue(value.allows(Severity.CRITICAL))
        self.assertEqual(AdmissionPolicy.from_dict(value.to_dict()), value)
        with self.assertRaises(FrozenInstanceError):
            value.max_pending = 1
        for changes in ({"max_pending": True}, {"max_pending": 0}, {"max_pending": 10001},
                        {"max_per_window": 1001}, {"max_per_group": 101}, {"window_seconds": 0},
                        {"window_seconds": 3601}, {"minimum_severity": "unknown"}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                AdmissionPolicy(**changes)
        with self.assertRaises(ValueError):
            AdmissionPolicy.from_dict(value.to_dict() | {"extra": 1})

    def test_admission_group_canonicalizes_identity_and_ignores_content_and_hostname(self):
        value = snapshot()
        key = group_key("lab", "telegram-ops-v1", value)
        changed = replace(value, alert_id="another", message="Different", hostname="renamed", mac_address="02-11-22-33-44-55")
        self.assertEqual(group_key("lab", "telegram-ops-v1", changed), key)
        for other in (replace(value, severity=Severity.CRITICAL), replace(value, mac_address="02:11:22:33:44:66")):
            self.assertNotEqual(group_key("lab", "telegram-ops-v1", other), key)
        self.assertNotEqual(group_key("other", "telegram-ops-v1", value), key)
        self.assertNotEqual(group_key("lab", "telegram-other", value), key)
        ipv4 = replace(value, mac_address=None, ip_address="198.51.100.10")
        mapped = replace(ipv4, ip_address="::ffff:198.51.100.10")
        self.assertEqual(group_key("lab", "telegram-ops-v1", ipv4), group_key("lab", "telegram-ops-v1", mapped))
        unknown = replace(value, mac_address=None, ip_address=None)
        self.assertEqual(group_key("lab", "telegram-ops-v1", unknown), group_key("lab", "telegram-ops-v1", replace(unknown, hostname="other")))

    def test_admission_windows_are_utc_fixed_and_half_open(self):
        start, end = fixed_window(NOW, 60)
        self.assertEqual((start, end), (NOW, NOW + timedelta(seconds=60)))
        self.assertEqual(fixed_window(end - timedelta(microseconds=1), 60), (start, end))
        self.assertEqual(fixed_window(end, 60)[0], end)
        self.assertEqual(fixed_window(NOW.astimezone(timezone(timedelta(hours=7))), 60), (start, end))
        for timestamp, seconds in ((datetime(2026, 1, 1), 60), (NOW, True), (NOW, 0),
                                   (datetime.max.replace(tzinfo=timezone.utc), 60)):
            with self.assertRaises(ValueError):
                fixed_window(timestamp, seconds)

    def test_admission_decision_is_immutable_metadata_with_consistent_outcome(self):
        values = dict(job_id="outbox:v1:" + "a" * 64, network_scope="lab", destination="telegram-ops-v1",
                      alert_id="alert-1", request_digest="b" * 64, group_key="c" * 64, policy_digest="d" * 64,
                      status="rejected", reason="capacity", observed_at=NOW, window_start=NOW,
                      window_end=NOW + timedelta(seconds=60))
        value = AdmissionDecision(**values)
        self.assertEqual(value.to_dict()["reason"], "capacity")
        self.assertNotIn("snapshot", value.to_dict())
        with self.assertRaises(FrozenInstanceError):
            value.status = "accepted"
        for changes in ({"status": "accepted"}, {"reason": None}, {"reason": "private-diagnostic"},
                        {"observed_at": NOW + timedelta(seconds=60)}, {"group_key": "invalid"}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                AdmissionDecision(**(values | changes))

    def test_admission_digests_are_stable_for_canonical_mappings(self):
        self.assertEqual(digest({"b": 2, "a": 1}), digest({"a": 1, "b": 2}))
        self.assertNotEqual(digest({"a": 1}), digest({"a": 2}))
