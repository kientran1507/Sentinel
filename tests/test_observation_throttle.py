import unittest
from datetime import datetime, timedelta, timezone

from services.discovery.models import ZTEObservation
from services.storage.observation_throttle import (
    DEFAULT_HEARTBEAT_SECONDS,
    RouterObservationThrottle,
    heartbeat_from_environment,
)

START = datetime(2026, 12, 12, tzinfo=timezone.utc)


def dhcp(seconds, **changes):
    metadata = {"ip_address": "192.168.2.6", "mac_address": "3a:b3:c4:c5:93:52", "hostname": "Redmi-Note-14",
                "interface": "SSID5", "remaining_lease": 3600 - seconds}
    metadata.update(changes)
    return ZTEObservation("zte_dhcp", START + timedelta(seconds=seconds), metadata)


class RouterObservationThrottleTests(unittest.TestCase):
    def test_unchanged_client_is_stored_once_per_heartbeat(self):
        throttle = RouterObservationThrottle(900)
        stored = [throttle.should_persist(dhcp(t)) for t in range(0, 1830, 30)]
        self.assertEqual(stored.count(True), 3)  # 0 s, 900 s and 1800 s
        self.assertTrue(stored[0] and stored[30] and stored[60])
        self.assertEqual(throttle.skipped, len(stored) - 3)

    def test_identifying_changes_are_stored_immediately_volatile_ones_are_not(self):
        throttle = RouterObservationThrottle(900)
        self.assertTrue(throttle.should_persist(dhcp(0)))
        self.assertFalse(throttle.should_persist(dhcp(30, rssi=-70)))
        self.assertTrue(throttle.should_persist(dhcp(60, interface="LAN2")))
        self.assertTrue(throttle.should_persist(dhcp(90, ip_address="192.168.2.7")))
        self.assertFalse(throttle.should_persist(dhcp(120, ip_address="192.168.2.7")))

    def test_sources_and_clients_are_independent(self):
        throttle = RouterObservationThrottle(900)
        self.assertTrue(throttle.should_persist(dhcp(0)))
        self.assertTrue(throttle.should_persist(ZTEObservation("zte_mesh", START, dict(dhcp(0).metadata))))
        self.assertTrue(throttle.should_persist(dhcp(0, mac_address="60:d9:c7:ca:b9:f8")))

    def test_disabled_or_unidentified_observations_are_always_stored(self):
        disabled = RouterObservationThrottle(0)
        self.assertTrue(all(disabled.should_persist(dhcp(t)) for t in (0, 30, 60)))
        throttle = RouterObservationThrottle(900)
        anonymous = ZTEObservation("zte_mesh", START, {"hostname": "x"})
        self.assertTrue(throttle.should_persist(anonymous))
        self.assertTrue(throttle.should_persist(anonymous))

    def test_clock_going_backwards_stores_again(self):
        throttle = RouterObservationThrottle(900)
        self.assertTrue(throttle.should_persist(dhcp(600)))
        self.assertTrue(throttle.should_persist(dhcp(0)))

    def test_environment(self):
        self.assertEqual(heartbeat_from_environment({}), DEFAULT_HEARTBEAT_SECONDS)
        self.assertEqual(heartbeat_from_environment({"SENTINEL_ROUTER_OBSERVATION_HEARTBEAT_SECONDS": "0"}), 0)
        for bad in ("-1", "86401", "soon", "1.5"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                heartbeat_from_environment({"SENTINEL_ROUTER_OBSERVATION_HEARTBEAT_SECONDS": bad})
        with self.assertRaises(ValueError):
            RouterObservationThrottle(-1)


if __name__ == "__main__":
    unittest.main()
