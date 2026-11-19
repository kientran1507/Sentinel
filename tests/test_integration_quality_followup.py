"""Small composition regressions: real SQLite and adapters, fixture sources only.

No external endpoints, production configuration, inherited test contracts or
automatic dispatcher are used. HTTP is replaced only at the opener boundary.
"""
import io
import json
import tempfile
import unittest
from contextlib import contextmanager
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from scripts.sentinel import main
from services.alerting.dispatch import OutboxDispatcher
from services.alerting.outbox import DispatchCadence
from services.alerting.remote import (
    DiscordQueueSender,
    HTTPSJSONTransport,
    MAX_RESPONSE_BYTES,
    TelegramQueueSender,
)
from services.alerting.transport import RemoteBinding
from services.storage import (
    DetectionRepository,
    OutboxRepository,
    SecurityEventRepository,
    SQLiteStorage,
)
from services.telemetry.host import collect_host
from tests.test_host_telemetry import journal_record
from tests.test_outbox_models import NOW, snapshot
from tests.test_remote_adapters import DISCORD_URL, TELEGRAM_TOKEN


@contextmanager
def temporary_storage():
    with tempfile.TemporaryDirectory(prefix="sentinel-integration-quality-") as directory:
        storage = SQLiteStorage(Path(directory) / "fixture.db")
        storage.initialize()
        try:
            yield storage
        finally:
            storage.close()


def database_snapshot(storage):
    """Compare every fixture table's complete rows, not only projected counts."""
    with storage.transaction() as connection:
        tables = connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
        ).fetchall()
        result = {}
        for row in tables:
            table = row["name"]
            identifier = '"' + table.replace('"', '""') + '"'
            result[table] = sorted(
                (tuple(value) for value in connection.execute("SELECT * FROM " + identifier)),
                key=repr,
            )
        return result


class FixtureHTTPResponse:
    def __init__(self, value, *, headers=None):
        self.code = 200
        self.headers = headers or {}
        self.body = io.BytesIO(json.dumps(value).encode("utf-8"))
        self.read_limits = []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.body.close()

    def read(self, limit):
        self.read_limits.append(limit)
        return self.body.read(limit)


class FixtureOpener:
    """A socket-boundary fixture; Request, JSON transport and senders stay real."""
    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []

    def open(self, request, *, timeout):
        self.requests.append((request, timeout))
        if not self.responses:
            raise AssertionError("unexpected additional provider request")
        return self.responses.pop(0)


def configured_dispatcher(storage, provider):
    repository = OutboxRepository(storage)
    destination = provider + "-fixture-v1"
    binding = (
        RemoteBinding.telegram("765432", "-100123")
        if provider == "telegram"
        else RemoteBinding.discord("123456", "987654")
    )
    job = repository.enqueue(
        network_scope="lab", destination=destination, provider=provider,
        snapshot=snapshot(), created_at=NOW,
    )
    repository.configure_cadence(
        network_scope="lab", destination=destination, provider=provider,
        policy=DispatchCadence(), now=NOW,
    )
    repository.configure_remote_binding(
        network_scope="lab", destination=destination, binding=binding, now=NOW,
    )
    transport = HTTPSJSONTransport(timeout=1)
    sender = (
        TelegramQueueSender(TELEGRAM_TOKEN, "-100123", transport)
        if provider == "telegram"
        else DiscordQueueSender(DISCORD_URL, "987654", transport)
    )
    dispatcher = OutboxDispatcher(
        repository, network_scope="lab", destinations={destination: sender}, clock=lambda: NOW,
    )
    return repository, dispatcher, job


class TestIntegrationQualityFollowup(unittest.TestCase):
    def test_interrupted_watch_preserves_complete_evidence_and_resolved_replay(self):
        records = "\n".join(json.dumps(journal_record(number)) for number in range(5))
        expected = collect_host(
            "ssh", scope="lab", collector="pi5", host_ip="198.51.100.5",
            runner=lambda arguments: records,
        )
        self.assertEqual((expected.status, len(expected.events)), ("available", 5))
        commands = []

        def collect_fixture(source, **settings):
            def runner(arguments):
                commands.append(arguments)
                return records
            return collect_host(source, runner=runner, **settings)

        arguments = [
            "host-watch", "ssh", "--scope", "lab", "--collector-id", "pi5",
            "--host-ip", "198.51.100.5", "--apply",
        ]
        with temporary_storage() as storage:
            with patch("scripts.sentinel.collect_host", side_effect=collect_fixture), \
                    patch("scripts.sentinel.load_dotenv"), \
                    patch("scripts.sentinel.get_storage_backend", return_value="sqlite"), \
                    patch("scripts.sentinel.SQLiteStorage", return_value=storage):
                with patch("scripts.sentinel.time.sleep", side_effect=KeyboardInterrupt):
                    self.assertEqual(main(arguments, output=io.StringIO()), 0)
                self.assertFalse(storage.is_initialized)
                storage.initialize()
                events = SecurityEventRepository(storage).query(network_scope="lab")
                self.assertEqual(
                    {event.event_id: event.to_dict() for event in events},
                    {event.event_id: event.to_dict() for event in expected.events},
                )
                repository = DetectionRepository(storage)
                findings = repository.query(network_scope="lab")
                self.assertEqual([finding.rule_id for finding in findings], ["AUTH-001"])
                finding = findings[0]
                self.assertEqual(set(finding.event_ids), {event.event_id for event in expected.events})
                self.assertEqual(
                    {event_id: event for event_id, event in repository.list_evidence(finding.finding_id, network_scope="lab")},
                    {event.event_id: event for event in expected.events},
                )
                repository.resolve(finding.finding_id, resolved_at=finding.last_seen + timedelta(seconds=1))
                before = database_snapshot(storage)
                self.assertEqual(main(arguments + ["--polls", "1"], output=io.StringIO()), 0)
                self.assertFalse(storage.is_initialized)
                storage.initialize()
                self.assertEqual(database_snapshot(storage), before)
                self.assertEqual(repository.get(finding.finding_id), finding)
                self.assertEqual(repository.get_state(finding.finding_id).status.value, "resolved")
            self.assertEqual(len(commands), 2)
            self.assertTrue(all(arguments[0] == "journalctl" for arguments in commands))

    def test_repeated_initialization_preserves_full_domain_state(self):
        with temporary_storage() as storage:
            repository = OutboxRepository(storage)
            original = repository.enqueue(
                network_scope="lab", destination="telegram-fixture-v1", provider="telegram",
                snapshot=snapshot(), created_at=NOW,
            )
            before = database_snapshot(storage)
            storage.initialize()
            self.assertEqual(database_snapshot(storage), before)
            storage.close()
            storage.close()
            storage.initialize()
            self.assertEqual(database_snapshot(storage), before)
            self.assertEqual(repository.get(original.job_id, network_scope="lab"), original)

    def test_real_transport_senders_dispatch_success_once_and_preserve_replay(self):
        cases = (
            ("telegram", {"ok": True, "result": {"id": 765432, "is_bot": True}},
             {"ok": True, "result": {"message_id": 1, "chat": {"id": -100123}}}),
            ("discord", {"id": "123456", "channel_id": "987654", "type": 1},
             {"id": "111", "channel_id": "987654", "webhook_id": "123456"}),
        )
        for provider, verification, confirmation in cases:
            with self.subTest(provider=provider), temporary_storage() as storage:
                repository, dispatcher, job = configured_dispatcher(storage, provider)
                responses = [FixtureHTTPResponse(verification), FixtureHTTPResponse(confirmation)]
                opener = FixtureOpener(responses)
                with patch("services.alerting.remote.build_opener", return_value=opener):
                    result = dispatcher.dispatch_one(job.job_id)
                    self.assertTrue(result.attempted)
                    self.assertEqual((result.job.status.value, result.job.attempt_count), ("sent", 1))
                    before = database_snapshot(storage)
                    storage.close()
                    storage.initialize()
                    self.assertFalse(dispatcher.dispatch_one(job.job_id).attempted)
                self.assertEqual(database_snapshot(storage), before)
                self.assertEqual([request.get_method() for request, _ in opener.requests], ["GET", "POST"])
                request, timeout = opener.requests[1]
                self.assertEqual(timeout, 1)
                payload = json.loads(request.data)
                if provider == "telegram":
                    self.assertEqual(payload["chat_id"], "-100123")
                    self.assertIn(job.snapshot.message, payload["text"])
                else:
                    self.assertEqual(payload["allowed_mentions"], {"parse": []})
                    self.assertEqual(payload["embeds"][0]["description"], job.snapshot.message)
                self.assertNotIn("omit-metadata", request.data.decode("utf-8"))
                self.assertEqual(opener.responses, [])
                self.assertTrue(all(response.body.closed for response in responses))
                self.assertTrue(all(response.read_limits == [MAX_RESPONSE_BYTES + 1] for response in responses))
                self.assertEqual(repository.get(job.job_id, network_scope="lab"), result.job)

    def test_http_200_telegram_rejections_keep_durable_safe_outcomes(self):
        cases = (
            ({"ok": False, "error_code": 400}, "failed", False),
            ({"ok": False, "error_code": 401}, "failed", True),
            ({"ok": False, "error_code": 400, "parameters": {"migrate_to_chat_id": -100999}}, "failed", True),
            ({"ok": False, "error_code": 999}, "retry_wait", False),
        )
        for reply, expected_status, blocked in cases:
            with self.subTest(reply=reply), temporary_storage() as storage:
                repository, dispatcher, job = configured_dispatcher(storage, "telegram")
                response = FixtureHTTPResponse(reply)
                opener = FixtureOpener([response])
                with patch("services.alerting.remote.build_opener", return_value=opener):
                    result = dispatcher.dispatch_one(job.job_id)
                    self.assertEqual(result.job.status.value, expected_status)
                    self.assertFalse(dispatcher.dispatch_one(job.job_id).attempted)
                self.assertEqual([request.get_method() for request, _ in opener.requests], ["GET"])
                self.assertEqual(
                    repository.inspect_transport(network_scope="lab", destination=job.destination)["blocked"], blocked,
                )
                before = database_snapshot(storage)
                storage.close()
                storage.initialize()
                self.assertEqual(database_snapshot(storage), before)
                self.assertTrue(response.body.closed)

    def test_discord_unusable_exhausted_budget_blocks_before_message_post(self):
        for reset_after in (None, "invalid", "86401"):
            with self.subTest(reset_after=reset_after), temporary_storage() as storage:
                repository, dispatcher, job = configured_dispatcher(storage, "discord")
                headers = {"X-RateLimit-Remaining": "0"}
                if reset_after is not None:
                    headers["X-RateLimit-Reset-After"] = reset_after
                response = FixtureHTTPResponse(
                    {"id": "123456", "channel_id": "987654", "type": 1}, headers=headers,
                )
                opener = FixtureOpener([response])
                with patch("services.alerting.remote.build_opener", return_value=opener):
                    self.assertTrue(dispatcher.dispatch_one(job.job_id).attempted)
                    self.assertTrue(repository.inspect_transport(network_scope="lab", destination=job.destination)["blocked"])
                    dispatcher.clock = lambda: NOW + timedelta(days=1)
                    before = database_snapshot(storage)
                    self.assertFalse(dispatcher.dispatch_one(job.job_id).attempted)
                    self.assertEqual(database_snapshot(storage), before)
                self.assertEqual([request.get_method() for request, _ in opener.requests], ["GET"])
                self.assertTrue(response.body.closed)



if __name__ == "__main__":
    unittest.main()
