"""Read-only, scoped metadata inspection shared by SQLite and PostgreSQL."""
import sqlite3
import tempfile
import unittest
from contextlib import closing, contextmanager
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from services.alerting.admission import AdmissionPolicy
from services.alerting.engine import Severity
from services.alerting.outbox import OutboxCursor
from services.commands.handler import CommandHandler
from services.discovery.device_registry import DeviceRegistry
from services.storage import OutboxRepository, SQLiteStorage
from services.storage.base import StorageInitializationError
from tests.test_outbox_models import NOW, snapshot


class OutboxInspectionContract:
    def inspection_seed(self, key="alert-1", repository=None, **changes):
        return (repository or OutboxRepository(self.storage)).admit(**(dict(network_scope="lab", destination="telegram-ops-v1",
                    provider="telegram", snapshot=snapshot(alert_id=key, message="private-stored-message"), created_at=NOW) | changes))

    def inspection_rows(self):
        with self.storage.transaction() as connection:
            return {table: [dict(row) for row in connection.execute("SELECT * FROM " + table + order).fetchall()]
                    for table, order in (("notification_outbox", " ORDER BY job_id"),
                        ("notification_outbox_attempts", " ORDER BY job_id, attempt_no"),
                        ("notification_deliveries", " ORDER BY attempt_id"),
                        ("notification_admissions", " ORDER BY job_id"),
                        ("notification_admission_policies", " ORDER BY network_scope, destination"))}

    def test_outbox_inspection_scoped_metadata_does_not_deserialize_payload(self):
        job = self.inspection_seed().job
        repository = OutboxRepository(self.storage)
        with self.storage.transaction() as connection:
            connection.execute("UPDATE notification_outbox SET snapshot=? WHERE job_id=?", ("invalid-private-payload", job.job_id))
        record = repository.inspect_job(job.job_id, network_scope="lab")
        self.assertEqual(record["job_id"], job.job_id)
        self.assertNotIn("snapshot", record)
        self.assertNotIn("invalid-private-payload", str(record))
        self.assertEqual(repository.query_metadata(network_scope="lab"), [record])
        self.assertIsNone(repository.inspect_job(job.job_id, network_scope="other"))
        self.assertEqual(repository.query_metadata(network_scope="other"), [])
        self.assertEqual(repository.inspect_attempts(job.job_id, network_scope="other"), [])

    def test_outbox_inspection_jobs_and_decisions_page_equal_times_with_exact_filters(self):
        repository = OutboxRepository(self.storage)
        for index in range(7):
            self.inspection_seed("accepted-" + str(index))
        rejected = OutboxRepository(self.storage, admission_policy=AdmissionPolicy(minimum_severity=Severity.CRITICAL))
        for index in range(7):
            self.inspection_seed("rejected-" + str(index), repository=rejected, destination="telegram-filtered")
        for kind in ("jobs", "admissions"):
            before, actual = None, []
            for _ in range(6):
                if kind == "jobs":
                    page = repository.query_metadata(network_scope="lab", destination="telegram-ops-v1", status="queued", before=before, limit=2)
                    rows = page
                else:
                    page = repository.admission_decisions(network_scope="lab", destination="telegram-filtered", status="rejected", reason="severity", before=before, limit=2)
                    rows = [value.to_dict() for value in page]
                if not rows:
                    break
                actual.extend(row["job_id"] for row in rows)
                last = rows[-1]
                before = OutboxCursor(kind, datetime.fromisoformat(last["created_at" if kind == "jobs" else "observed_at"]), last["job_id"])
            self.assertEqual(len(actual), 7)
            self.assertEqual(actual, sorted(set(actual), reverse=True))

    def test_outbox_inspection_rejects_wrong_cursor_domains_and_limits_before_sql(self):
        repository = OutboxRepository(self.storage)
        job = self.inspection_seed().job
        with patch.object(self.storage, "transaction") as transaction:
            for limit in (0, 101, True, "5"):
                with self.assertRaises(ValueError):
                    repository.query_metadata(network_scope="lab", limit=limit)
            with self.assertRaises(ValueError):
                repository.query_metadata(network_scope="lab", before=OutboxCursor("admissions", NOW, job.job_id))
            with self.assertRaises(ValueError):
                repository.admission_decisions(network_scope="lab", before=OutboxCursor("jobs", NOW, job.job_id))
            with self.assertRaises(ValueError):
                repository.admission_decisions(network_scope="lab", status="accepted", reason="capacity")
            transaction.assert_not_called()

    def test_outbox_inspection_attempt_metadata_excludes_other_scope_history(self):
        repository = OutboxRepository(self.storage)
        job = self.inspection_seed().job
        claimed = repository.claim(job.job_id, network_scope="lab", now=NOW)
        repository.complete(job.job_id, claimed.active_attempt_id, network_scope="lab", now=NOW, outcome="uncertain")
        attempts = repository.inspect_attempts(job.job_id, network_scope="lab")
        self.assertEqual([(row["attempt_no"], row["status"], row["outcome"]) for row in attempts], [(1, "failed", "uncertain")])
        self.assertNotIn("private-stored-message", str(attempts))
        with self.storage.transaction() as connection:
            connection.execute("UPDATE notification_deliveries SET network_scope=? WHERE attempt_id=?", ("other", claimed.active_attempt_id))
        self.assertEqual(repository.inspect_attempts(job.job_id, network_scope="lab"), [])


class OutboxInspectionCommandsContract:
    def inspection_handler(self):
        return CommandHandler(DeviceRegistry(), outbox_repository=OutboxRepository(self.storage), detection_scope="lab",
                              allowed_users={"telegram": {"10"}, "discord": {"20"}}, rate_limit=100)

    def inspection_command(self, handler, text, **changes):
        return handler.handle(text, **(dict(platform="telegram", user_id="10") | changes))

    def test_outbox_commands_inspect_uncertain_job_and_three_attempts_without_writes(self):
        handler = self.inspection_handler(); repository = handler.outbox_repository
        job = self.inspection_seed().job
        now = NOW
        for outcome in ("retry", "retry", "uncertain"):
            claimed = repository.claim(job.job_id, network_scope="lab", now=now)
            job = repository.complete(job.job_id, claimed.active_attempt_id, network_scope="lab", now=now, outcome=outcome)
            now = job.next_attempt_at
        before = self.inspection_rows()
        transaction = self.storage.transaction
        @contextmanager
        def read_only():
            with transaction() as connection:
                case = self
                class Connection:
                    def execute(self, query, parameters=()):
                        case.assertTrue(query.lstrip().upper().startswith("SELECT"))
                        case.assertNotIn("snapshot", query.lower())
                        return connection.execute(query, parameters)
                yield Connection()
        with patch.object(self.storage, "transaction", side_effect=read_only):
            detail = self.inspection_command(handler, '/outbox-job ' + job.job_id)
            self.assertTrue(detail.ok, detail.text)
            self.assertTrue(self.inspection_command(handler, '/outbox --status uncertain').ok)
            self.assertTrue(self.inspection_command(handler, '/admissions --status accepted').ok)
        self.assertEqual(self.inspection_rows(), before)
        self.assertEqual(detail.data["job"]["status"], "uncertain")
        self.assertEqual([row["attempt_no"] for row in detail.data["attempts"]], [3, 2, 1])
        self.assertIn("acceptance is unknown", detail.text)
        self.assertNotIn("private-stored-message", detail.text + str(detail.data))
        self.assertNotIn("request_digest", detail.data["admission"])

    def test_outbox_commands_authorization_scope_and_rate_limit_precede_reads(self):
        handler = self.inspection_handler()
        with patch.object(handler.outbox_repository, "query_metadata") as query:
            self.assertFalse(self.inspection_command(handler, '/outbox', user_id="999").ok)
            handler.detection_scope = None
            self.assertFalse(self.inspection_command(handler, '/outbox').ok)
            handler.detection_scope = "lab"; handler.rate_limit = 1
            self.assertFalse(self.inspection_command(handler, '/outbox').ok)
            query.assert_not_called()
        handler = self.inspection_handler(); handler.outbox_repository = None
        self.assertFalse(self.inspection_command(handler, '/admissions').ok)

    def test_outbox_commands_invalid_options_and_swapped_cursors_precede_reads(self):
        handler = self.inspection_handler(); job_id = "outbox:v1:" + "a" * 64
        jobs = OutboxCursor("jobs", NOW, job_id).to_token()
        admissions = OutboxCursor("admissions", NOW, job_id).to_token()
        commands = ('/outbox --limit 4', '/outbox --status wrong', '/outbox --scope other',
                    '/outbox --destination bad/url', '/outbox --limit 1 --limit 2', '/outbox --before invalid',
                    '/outbox --before ' + admissions, '/outbox-job invalid', '/outbox-job ' + job_id + ' extra',
                    '/admissions --status wrong', '/admissions --reason unknown', '/admissions --status accepted --reason capacity',
                    '/admissions --before ' + jobs, '/admissions --before ' + 'a' * 513)
        with patch.object(self.storage, "transaction") as transaction:
            for text in commands:
                with self.subTest(command=text):
                    self.assertFalse(self.inspection_command(handler, text).ok)
            transaction.assert_not_called()

    def test_outbox_commands_scoped_missing_and_pre_policy_job_are_honest(self):
        handler = self.inspection_handler()
        foreign = self.inspection_seed(network_scope="other").job
        missing = self.inspection_command(handler, '/outbox-job outbox:v1:' + '0' * 64)
        hidden = self.inspection_command(handler, '/outbox-job ' + foreign.job_id)
        self.assertEqual((missing.text, missing.data), (hidden.text, hidden.data))
        self.assertFalse(hidden.ok)
        result = self.inspection_seed()
        with self.storage.transaction() as connection:
            connection.execute("DELETE FROM notification_admissions WHERE job_id=?", (result.job.job_id,))
        detail = self.inspection_command(handler, '/outbox-job ' + result.job.job_id)
        self.assertTrue(detail.ok)
        self.assertIsNone(detail.data["admission"])
        self.assertIn("Record unavailable", detail.text)

    def test_outbox_commands_page_with_filters_and_sanitized_admission_reasons(self):
        handler = self.inspection_handler()
        rejected = OutboxRepository(self.storage, admission_policy=AdmissionPolicy(minimum_severity=Severity.CRITICAL))
        for index in range(7):
            self.inspection_seed("accepted-" + str(index))
            self.inspection_seed("rejected-" + str(index), repository=rejected, destination="telegram-filtered")
        for text in ('/outbox --limit 2 --destination telegram-ops-v1 --status queued',
                     '/admissions --limit 2 --destination telegram-filtered --status rejected --reason severity'):
            identifiers = []
            for _ in range(5):
                reply = self.inspection_command(handler, text)
                self.assertTrue(reply.ok)
                identifiers.extend(row["job_id"] for row in reply.data["records"])
                self.assertNotIn("private-stored-message", reply.text + str(reply.data))
                if reply.data["next_cursor"] is None:
                    break
                text = reply.text.split('Next: ', 1)[1]
                self.assertIn('--destination ', text)
                self.assertIn('--status ', text)
            else:
                self.fail("inspection pagination did not terminate")
            self.assertEqual(len(identifiers), 7)
            self.assertEqual(identifiers, sorted(set(identifiers), reverse=True))

    def test_outbox_commands_failures_discard_partial_metadata_and_driver_diagnostics(self):
        handler = self.inspection_handler(); job = self.inspection_seed().job
        for method, text in (("query_metadata", '/outbox'), ("admission_decisions", '/admissions'),
                             ("get_cadence", '/outbox-job ' + job.job_id), ("inspect_transport", '/outbox-job ' + job.job_id),
                             ("inspect_attempts", '/outbox-job ' + job.job_id), ("get_admission", '/outbox-job ' + job.job_id)):
            with patch.object(handler.outbox_repository, method, side_effect=RuntimeError("private-db-row")):
                with self.assertLogs("services.commands.outbox", level="ERROR") as logs:
                    response = self.inspection_command(handler, text)
            self.assertFalse(response.ok)
            self.assertEqual(response.data, {})
            self.assertNotIn("private-db-row", response.text + '\n'.join(logs.output))

    def test_outbox_commands_display_limits_include_unicode_and_all_attempts(self):
        from services.commands.renderers import render_discord, render_telegram
        from tests.test_command_renderers import FakeDiscord
        handler = self.inspection_handler(); repository = handler.outbox_repository
        destination = 'd' * 64
        for index in range(4):
            result = self.inspection_seed(snapshot=snapshot(alert_id='😀' * 125 + str(index)), destination=destination, provider='p' * 32)
        job = result.job; now = NOW
        for outcome in ("retry", "retry", "sent"):
            claimed = repository.claim(job.job_id, network_scope="lab", now=now)
            job = repository.complete(job.job_id, claimed.active_attempt_id, network_scope="lab", now=now, outcome=outcome)
            now = job.next_attempt_at
        for text in ('/outbox', '/admissions', '/outbox-job ' + job.job_id):
            response = self.inspection_command(handler, text)
            self.assertTrue(response.ok)
            rendered, mode = render_telegram(response)
            self.assertIsNone(mode)
            self.assertLess(len(rendered.encode('utf-16-le')) // 2, 4096)
            self.assertLess(len(render_discord(response, FakeDiscord).kwargs['description'].encode('utf-16-le')) // 2, 4096)


class TestSQLiteOutboxInspection(OutboxInspectionContract, OutboxInspectionCommandsContract, unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.storage = SQLiteStorage(Path(directory.name) / 'inspection.db')
        self.storage.initialize()
        self.addCleanup(self.storage.close)

    def previous_inspection_schema(self):
        result = self.inspection_seed()
        with self.storage.transaction() as connection:
            for name in ("idx_outbox_scope_created", "idx_admissions_destination_time"):
                connection.execute("DROP INDEX " + name)
            connection.execute("UPDATE storage_metadata SET schema_version=14")
        self.storage.close()
        return result

    def test_outbox_inspection_index_upgrade_preserves_job_and_admission(self):
        original = self.previous_inspection_schema()
        self.storage.initialize()
        repository = OutboxRepository(self.storage)
        self.assertEqual(repository.get(original.job.job_id, network_scope="lab"), original.job)
        self.assertEqual(repository.get_admission(original.job.job_id, network_scope="lab"), original.decision)

    def test_outbox_inspection_failed_index_upgrade_rolls_back_and_recovers(self):
        from services.storage.migrations import OUTBOX_INSPECTION_STATEMENTS
        original = self.previous_inspection_schema()
        with patch("services.storage.sqlite.OUTBOX_INSPECTION_STATEMENTS", OUTBOX_INSPECTION_STATEMENTS + ("INVALID SQL",)):
            with self.assertRaises(StorageInitializationError):
                self.storage.initialize()
        with closing(sqlite3.connect(self.storage.database_path)) as connection:
            self.assertEqual(connection.execute("SELECT schema_version FROM storage_metadata").fetchone()[0], 14)
            self.assertIsNone(connection.execute("SELECT name FROM sqlite_master WHERE name='idx_outbox_scope_created'").fetchone())
        self.storage.initialize()
        self.assertEqual(OutboxRepository(self.storage).get(original.job.job_id, network_scope="lab"), original.job)
