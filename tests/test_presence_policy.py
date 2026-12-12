import unittest
from datetime import datetime, timezone

from services.alerting.engine import AlertEngine, AlertType
from services.alerting.presence_policy import (
    PresenceNotificationPolicy,
    normalize_mac,
    parse_quiet_macs,
)
from services.discovery.models import DeviceEvent, DeviceEventType, ZTEDevice

MAC = "3a:b3:c4:c5:93:52"
OTHER = "60:d9:c7:ca:b9:f8"


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


class RecordingManager:
    def __init__(self):
        self.sent = []

    def notify(self, alert):
        self.sent.append(alert)
        return {"recording": True}

    def test(self, provider_name="all"):
        return {"recording": True}


def alert(event_type, mac=MAC):
    device = ZTEDevice(mac_address=mac, ip_address="192.168.2.6", hostname="Redmi-Note-14")
    event = DeviceEvent(event_type=event_type, mac_address=mac, timestamp=datetime.now(timezone.utc), device=device)
    return AlertEngine().handle_event(event)


OFFLINE = DeviceEventType.DEVICE_OFFLINE
RECOVERED = DeviceEventType.DEVICE_RECOVERED
DISCOVERED = DeviceEventType.DEVICE_DISCOVERED


class PresencePolicyTests(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.manager = RecordingManager()
        self.policy = PresenceNotificationPolicy(
            self.manager, offline_delay=300, repeat_cooldown=600, clock=self.clock,
        )

    def sent_types(self):
        return [a.alert_type for a in self.manager.sent]

    def test_short_flap_sends_nothing(self):
        self.assertEqual(self.policy.notify(alert(OFFLINE)), {})
        self.clock.advance(90)
        self.policy.flush_due()
        self.policy.notify(alert(RECOVERED))
        self.clock.advance(1000)
        self.assertEqual(self.policy.flush_due(), 0)
        self.assertEqual(self.manager.sent, [])
        self.assertEqual(self.policy.suppressed, 1)
        self.assertEqual(self.policy.pending(), 0)

    def test_real_outage_is_delivered_after_delay_then_recovery(self):
        self.policy.notify(alert(OFFLINE))
        self.clock.advance(299)
        self.assertEqual(self.policy.flush_due(), 0)
        self.clock.advance(1)
        self.assertEqual(self.policy.flush_due(), 1)
        self.policy.notify(alert(RECOVERED))
        self.assertEqual(self.sent_types(), [AlertType.DEVICE_OFFLINE, AlertType.DEVICE_RECOVERED])

    def test_repeat_outages_within_cooldown_are_muted_with_their_recoveries(self):
        self.policy.notify(alert(OFFLINE))
        self.clock.advance(300)
        self.policy.flush_due()
        self.policy.notify(alert(RECOVERED))
        self.clock.advance(60)
        self.policy.notify(alert(OFFLINE))
        self.clock.advance(400)
        self.policy.flush_due()
        self.policy.notify(alert(RECOVERED))
        self.assertEqual(self.sent_types(), [AlertType.DEVICE_OFFLINE, AlertType.DEVICE_RECOVERED])
        self.clock.advance(600)
        self.policy.notify(alert(OFFLINE))
        self.clock.advance(300)
        self.assertEqual(self.policy.flush_due(), 1)

    def test_recovery_without_known_offline_is_delivered(self):
        self.policy.notify(alert(RECOVERED))
        self.assertEqual(self.sent_types(), [AlertType.DEVICE_RECOVERED])

    def test_quiet_devices_never_notify_presence_but_still_report_new_devices(self):
        policy = PresenceNotificationPolicy(self.manager, quiet_macs=["3A-B3-C4-C5-93-52"], clock=self.clock)
        policy.notify(alert(OFFLINE))
        self.clock.advance(10_000)
        policy.flush_due()
        policy.notify(alert(RECOVERED))
        policy.notify(alert(DISCOVERED))
        self.assertEqual(self.sent_types(), [AlertType.UNKNOWN_DEVICE])

    def test_devices_are_tracked_independently(self):
        self.policy.notify(alert(OFFLINE))
        self.policy.notify(alert(OFFLINE, OTHER))
        self.policy.notify(alert(RECOVERED))
        self.clock.advance(300)
        self.assertEqual(self.policy.flush_due(), 1)
        self.assertEqual(self.manager.sent[0].originating_event.mac_address, OTHER)

    def test_zero_delay_sends_immediately(self):
        policy = PresenceNotificationPolicy(self.manager, offline_delay=0, clock=self.clock)
        policy.notify(alert(OFFLINE))
        self.assertEqual(self.sent_types(), [AlertType.DEVICE_OFFLINE])

    def test_other_attributes_pass_through(self):
        self.assertEqual(self.policy.test(), {"recording": True})

    def test_environment_configuration(self):
        policy = PresenceNotificationPolicy.from_environment(self.manager, environ={
            "SENTINEL_OFFLINE_NOTIFY_DELAY_SECONDS": "120",
            "SENTINEL_OFFLINE_REPEAT_COOLDOWN_SECONDS": "0",
            "SENTINEL_QUIET_PRESENCE_MACS": "3ab3c4c59352; 60:D9:C7:CA:B9:F8",
        })
        self.assertEqual(policy.offline_delay, 120)
        self.assertEqual(policy.repeat_cooldown, 0)
        self.assertEqual(policy.quiet_macs, {MAC, OTHER})
        defaults = PresenceNotificationPolicy.from_environment(self.manager, environ={})
        self.assertEqual((defaults.offline_delay, defaults.repeat_cooldown), (300, 600))

    def test_invalid_configuration_is_rejected(self):
        with self.assertRaises(ValueError):
            PresenceNotificationPolicy.from_environment(self.manager, environ={"SENTINEL_QUIET_PRESENCE_MACS": "phone"})
        with self.assertRaises(ValueError):
            PresenceNotificationPolicy.from_environment(self.manager, environ={"SENTINEL_OFFLINE_NOTIFY_DELAY_SECONDS": "-1"})
        with self.assertRaises(ValueError):
            PresenceNotificationPolicy.from_environment(self.manager, environ={"SENTINEL_OFFLINE_NOTIFY_DELAY_SECONDS": "soon"})

    def test_mac_helpers(self):
        self.assertEqual(normalize_mac("3A-B3-C4-C5-93-52"), MAC)
        self.assertEqual(parse_quiet_macs(""), frozenset())


if __name__ == "__main__":
    unittest.main()
