"""Device presence through admission, restart and dispatch on disposable storage."""
import os
import sqlite3
import ssl
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from scripts.sentinel import create_runtime, configured_router_client
from services.alerting.remote import HTTPSJSONTransport
from services.discovery.models import ZTEDevice
from tests.test_remote_adapters import (DISCORD_URL, TELEGRAM_TOKEN, discord_verified,
                                       discord_sent, telegram_verified, telegram_sent)


class TestPresenceDeliveryRuntime(unittest.TestCase):
    def test_router_trust_configuration(self):
        env = dict(ZTE_ROUTER_URL="https://fixture.invalid", ZTE_USERNAME="fixture",
                   ZTE_PASSWORD="fixture")
        with patch.dict(os.environ, env, clear=True):
            self.assertTrue(configured_router_client().verify_tls)
            os.environ["ZTE_CA_FILE"] = "fixture-ca.pem"
            with patch("ssl.create_default_context", wraps=ssl.create_default_context) as context:
                with self.assertRaises(RuntimeError):
                    configured_router_client()
                context.assert_called_once_with(cafile="fixture-ca.pem")
            os.environ["ZTE_VERIFY_TLS"] = "false"
            with self.assertRaises(RuntimeError):
                configured_router_client()
            del os.environ["ZTE_CA_FILE"]
            self.assertFalse(configured_router_client().verify_tls)
            os.environ.update(ZTE_ROUTER_URL="http://fixture.invalid", ZTE_VERIFY_TLS="true")
            with self.assertRaises(RuntimeError):
                configured_router_client()

    def test_invalid_destination_or_mode_leaves_existing_database_untouched(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "before-upgrade.db"
            connection = sqlite3.connect(database)
            try:
                with connection:
                    connection.execute("CREATE TABLE fixture_marker (value INTEGER)")
                    connection.execute("INSERT INTO fixture_marker VALUES (17)")
            finally:
                connection.close()
            original = database.read_bytes()
            settings = dict(SENTINEL_DATABASE_PATH=str(database), ZTE_ROUTER_URL="http://fixture.invalid",
                            ZTE_USERNAME="fixture", ZTE_PASSWORD="fixture", DISCORD_WEBHOOK_URL=DISCORD_URL)
            for mode in ("presence-cooldown", "misspelled"):
                with self.subTest(mode=mode), patch.dict(os.environ, settings, clear=True):
                    os.environ["SENTINEL_NOTIFICATION_MODE"] = mode
                    with self.assertRaises(ValueError):
                        create_runtime()
                    self.assertEqual(database.read_bytes(), original)

    def test_twenty_presence_transitions_keep_history_and_deliver_first_pair_across_restart(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, dict(
                SENTINEL_DATABASE_PATH=str(Path(directory) / "fixture.db"), SENTINEL_NETWORK_SCOPE="lab",
                ZTE_ROUTER_URL="http://fixture.invalid", ZTE_USERNAME="fixture", ZTE_PASSWORD="fixture",
                SENTINEL_NOTIFICATION_MODE="presence-cooldown", DISCORD_WEBHOOK_URL=DISCORD_URL,
                DISCORD_EXPECTED_CHANNEL_ID="987654", TELEGRAM_BOT_TOKEN=TELEGRAM_TOKEN,
                TELEGRAM_CHAT_ID="-100123", SENTINEL_OFFLINE_NOTIFY_DELAY_SECONDS="0"), clear=True):
            runtime = create_runtime()
            device = ZTEDevice("02:00:00:00:00:01", hostname="fixture")
            now = datetime.now(timezone.utc) + timedelta(seconds=1)
            messages = {"discord": [], "telegram": []}

            def request(method, url, payload=None):
                if "discord.com/" in url:
                    if method == "POST":
                        messages["discord"].append(payload["embeds"][0]["title"])
                        return discord_sent()
                    return discord_verified()
                if method == "POST":
                    messages["telegram"].append(payload["text"])
                    return telegram_sent()
                return telegram_verified()

            try:
                with patch.object(HTTPSJSONTransport, "request", side_effect=request):
                    for cycle in range(10):
                        if cycle in (0, 5):
                            if cycle == 5:
                                runtime.stop()
                                runtime = create_runtime()
                            runtime.dispatcher.clock = lambda: now
                            self.assertEqual(runtime.presence_tracker.update([device]), [])
                        for present in (False, True):
                            events = []
                            for _ in range(1 if present else 3):
                                events.extend(runtime.presence_tracker.update([device] if present else []))
                            self.assertEqual(len(events), 1)
                            runtime.monitor.on_event(events[0])
                            runtime.event_bus.publish(events[0])
                            now += timedelta(seconds=11)
                            runtime.dispatcher.poll_configured_destinations()
                self.assertEqual(len(runtime.command_service.handler.alert_history.recent(100)), 10)
                with runtime.storage.transaction() as db:
                    for table, expected in (("device_events", 20), ("alerts", 20),
                                            ("notification_admissions", 40), ("notification_deliveries", 4)):
                        self.assertEqual(db.execute("SELECT COUNT(*) AS n FROM " + table).fetchone()["n"], expected)
                    self.assertEqual(db.execute("SELECT COUNT(*) AS n FROM notification_outbox WHERE status='sent'").fetchone()["n"], 4)
                for pair in messages.values():
                    self.assertEqual(len(pair), 2)
                    self.assertIn("offline", pair[0].lower())
                    self.assertIn("recovered", pair[1].lower())
            finally:
                runtime.stop()

    def test_flap_hold_cancels_short_outages_before_admission(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, dict(
                SENTINEL_DATABASE_PATH=str(Path(directory) / "fixture.db"), SENTINEL_NETWORK_SCOPE="lab",
                ZTE_ROUTER_URL="http://fixture.invalid", ZTE_USERNAME="fixture", ZTE_PASSWORD="fixture",
                SENTINEL_NOTIFICATION_MODE="presence-cooldown", DISCORD_WEBHOOK_URL=DISCORD_URL,
                DISCORD_EXPECTED_CHANNEL_ID="987654", SENTINEL_OFFLINE_NOTIFY_DELAY_SECONDS="300"), clear=True):
            runtime = create_runtime()
            try:
                policy = runtime.monitor.after_poll.args[0].__self__
                self.assertEqual((policy.offline_delay, policy.repeat_cooldown), (300, 0))
                clock = [1000.0]
                policy._clock = lambda: clock[0]
                device = ZTEDevice("02:00:00:00:00:01", hostname="fixture")
                self.assertEqual(runtime.presence_tracker.update([device]), [])

                def outage(seconds_gone):
                    events = []
                    for _ in range(3):
                        events.extend(runtime.presence_tracker.update([]))
                    for event in events:
                        runtime.monitor.on_event(event)
                        runtime.event_bus.publish(event)
                    clock[0] += seconds_gone
                    runtime.monitor.after_poll()
                    returned = runtime.presence_tracker.update([device])
                    for event in returned:
                        runtime.monitor.on_event(event)
                        runtime.event_bus.publish(event)

                outage(90)
                outage(150)
                with runtime.storage.transaction() as db:
                    count = lambda table: db.execute("SELECT COUNT(*) AS n FROM " + table).fetchone()["n"]
                    self.assertEqual((count("device_events"), count("alerts")), (4, 4))
                    self.assertEqual(count("notification_admissions"), 0)
                outage(301)
                with runtime.storage.transaction() as db:
                    self.assertEqual(db.execute(
                        "SELECT COUNT(*) AS n FROM notification_admissions WHERE status='accepted'").fetchone()["n"], 2)
            finally:
                runtime.stop()
