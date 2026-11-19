"""Shared atomic admission, severity and repeated-alert budgets on disposable SQL."""
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from datetime import timedelta
from pathlib import Path
from threading import Barrier
from unittest.mock import patch

from services.alerting.admission import AdmissionPolicy
from services.alerting.engine import Severity
from services.alerting.outbox import OutboxJob, RetryPolicy
from services.storage import OutboxAdmissionError, OutboxConflictError, OutboxRepository, SQLiteStorage
from services.storage.base import StorageInitializationError
from tests.test_outbox_models import NOW, snapshot


class AdmissionContract:
    def admission_repository(self, **changes):
        return OutboxRepository(self.storage, admission_policy=AdmissionPolicy(**changes))

    def admit_alert(self, repository, key="alert-1", **changes):
        return repository.admit(**(dict(network_scope="lab", destination="telegram-ops-v1", provider="telegram",
                                       snapshot=snapshot(alert_id=key), created_at=NOW) | changes))

    def admission_rows(self):
        with self.storage.transaction() as connection:
            return {table: [dict(row) for row in connection.execute("SELECT * FROM " + table + order).fetchall()]
                    for table, order in (("notification_outbox", " ORDER BY job_id"),
                                         ("notification_admissions", " ORDER BY job_id"),
                                         ("notification_admission_policies", " ORDER BY network_scope, destination"))}

    def test_admission_severity_rejections_are_durable_and_public_enqueue_cannot_bypass(self):
        repository = self.admission_repository(minimum_severity=Severity.CRITICAL)
        first = self.admit_alert(repository)
        self.assertEqual((first.status, first.decision.reason, first.job), ("rejected", "severity", None))
        self.assertEqual(repository.get_admission(first.decision.job_id, network_scope="lab"), first.decision)
        self.assertEqual(self.admit_alert(repository, created_at=NOW + timedelta(minutes=1)), first)
        with self.assertRaises(OutboxAdmissionError) as error:
            repository.enqueue(network_scope="lab", destination="telegram-ops-v1", provider="telegram",
                               snapshot=snapshot(alert_id="alert-2"), created_at=NOW)
        self.assertEqual(error.exception.decision.reason, "severity")
        self.assertEqual(len(repository.admission_decisions(network_scope="lab")), 2)
        self.assertEqual(repository.due(network_scope="lab", now=NOW), [])
        with self.assertRaises(OutboxConflictError):
            self.admit_alert(repository, snapshot=snapshot(message="Changed content"))

    def test_admission_capacity_counts_queued_inflight_waiting_and_uncertain(self):
        repository = self.admission_repository(max_pending=1)
        first = self.admit_alert(repository)
        claimed = repository.claim(first.job.job_id, network_scope="lab", now=NOW)
        for state in ("in_flight", "retry_wait", "uncertain"):
            if state == "retry_wait":
                repository.complete(claimed.job_id, claimed.active_attempt_id, network_scope="lab", outcome="retry", now=NOW)
            elif state == "uncertain":
                claimed = repository.claim(first.job.job_id, network_scope="lab", now=NOW + timedelta(seconds=30))
                repository.complete(claimed.job_id, claimed.active_attempt_id, network_scope="lab", outcome="uncertain", now=NOW + timedelta(seconds=30))
            result = self.admit_alert(repository, key="rejected-" + state, created_at=NOW + timedelta(seconds=30))
            self.assertEqual(result.decision.reason, "capacity")
        self.assertEqual(len(repository.admission_decisions(network_scope="lab")), 4)

    def test_admission_terminal_jobs_free_capacity_but_not_destination_window_budget(self):
        repository = self.admission_repository(max_pending=1, max_per_window=2, max_per_group=2)
        for key, outcome in (("alert-1", "sent"), ("alert-2", "rejected")):
            job = self.admit_alert(repository, key=key).job
            claimed = repository.claim(job.job_id, network_scope="lab", now=NOW)
            repository.complete(job.job_id, claimed.active_attempt_id, network_scope="lab", outcome=outcome, now=NOW)
        rejected = self.admit_alert(repository, key="alert-3")
        self.assertEqual(rejected.decision.reason, "destination-rate")
        later = self.admit_alert(repository, key="alert-4", created_at=NOW + timedelta(seconds=60))
        self.assertEqual(later.status, "accepted")
        self.assertEqual(self.admit_alert(repository, key="alert-3", created_at=NOW + timedelta(seconds=60)), rejected)

    def test_admission_group_limit_separates_devices_severity_and_event_class(self):
        from services.alerting.engine import AlertType
        from services.discovery.models import DeviceEventType
        repository = self.admission_repository(max_per_group=1)
        self.assertEqual(self.admit_alert(repository).status, "accepted")
        repeated = self.admit_alert(repository, key="repeat", snapshot=snapshot(alert_id="repeat", hostname="new-name", message="Changed text"))
        self.assertEqual(repeated.decision.reason, "group-rate")
        for key, changes in (("other-device", {"mac_address": "02:11:22:33:44:66"}),
                             ("escalation", {"severity": Severity.CRITICAL}),
                             ("recovered", {"alert_type": AlertType.DEVICE_RECOVERED, "event_type": DeviceEventType.DEVICE_RECOVERED})):
            self.assertEqual(self.admit_alert(repository, key=key, snapshot=snapshot(alert_id=key, **changes)).status, "accepted")

    def test_admission_fixed_window_boundary_is_exact_and_scopes_destinations_are_independent(self):
        repository = self.admission_repository(max_per_window=1, max_per_group=1)
        first = self.admit_alert(repository)
        before = self.admit_alert(repository, key="before", created_at=NOW + timedelta(seconds=60) - timedelta(microseconds=1))
        self.assertEqual(before.decision.reason, "destination-rate")
        boundary = self.admit_alert(repository, key="boundary", created_at=NOW + timedelta(seconds=60))
        self.assertEqual(boundary.status, "accepted")
        self.assertEqual(boundary.decision.window_start, NOW + timedelta(seconds=60))
        self.assertEqual(self.admit_alert(repository, network_scope="other").status, "accepted")
        self.assertEqual(self.admit_alert(repository, destination="telegram-other").status, "accepted")
        self.assertIsNone(repository.get_admission(first.job.job_id, network_scope="other"))

    def test_admission_replay_preserves_full_decision_job_state_and_budget_rows(self):
        repository = self.admission_repository()
        first = self.admit_alert(repository)
        claimed = repository.claim(first.job.job_id, network_scope="lab", now=NOW)
        before = self.admission_rows()
        repeated = self.admit_alert(repository, created_at=NOW + timedelta(seconds=10))
        self.assertEqual(repeated.decision.to_dict(), first.decision.to_dict())
        self.assertEqual(repeated.job, claimed)
        self.assertEqual(self.admission_rows(), before)
        self.storage.close(); self.storage.initialize()
        self.assertEqual(repository.get_admission(first.job.job_id, network_scope="lab"), first.decision)
        self.assertEqual(self.admission_rows(), before)

    def test_admission_concurrent_capacity_checks_allow_only_one_new_job(self):
        policy = AdmissionPolicy(max_pending=1)
        left = OutboxRepository(self.storage, admission_policy=policy)
        right = OutboxRepository(self.independent_storage(), admission_policy=policy)
        barrier = Barrier(2)
        def admit(repository, key):
            barrier.wait(timeout=5)
            return self.admit_alert(repository, key=key)
        with ThreadPoolExecutor(max_workers=2) as pool:
            one, two = pool.submit(admit, left, "one"), pool.submit(admit, right, "two")
            results = [one.result(timeout=10), two.result(timeout=10)]
        self.assertEqual(sum(result.status == "accepted" for result in results), 1)
        self.assertEqual([result.decision.reason for result in results if result.status == "rejected"], ["capacity"])
        self.assertEqual(len(left.admission_decisions(network_scope="lab")), 2)

    def test_admission_concurrent_duplicate_and_group_checks_keep_one_budget_charge(self):
        policy = AdmissionPolicy(max_per_group=1)
        left = OutboxRepository(self.storage, admission_policy=policy)
        right = OutboxRepository(self.independent_storage(), admission_policy=policy)
        for duplicate in (True, False):
            barrier = Barrier(2)
            def admit(repository, key):
                barrier.wait(timeout=5)
                values = {} if duplicate else {"snapshot": snapshot(alert_id=key, mac_address="02:11:22:33:44:66")}
                return self.admit_alert(repository, key=key, **values)
            with ThreadPoolExecutor(max_workers=2) as pool:
                one = pool.submit(admit, left, "same" if duplicate else "other-one")
                two = pool.submit(admit, right, "same" if duplicate else "other-two")
                results = [one.result(timeout=10), two.result(timeout=10)]
            if duplicate:
                self.assertEqual(results[0], results[1])
            else:
                self.assertEqual(sum(result.status == "accepted" for result in results), 1)
                self.assertEqual([result.decision.reason for result in results if result.status == "rejected"], ["group-rate"])
        self.assertEqual(len(left.due(network_scope="lab", now=NOW)), 2)

    def test_admission_profile_is_pinned_and_cannot_be_reset_by_a_different_writer(self):
        repository = self.admission_repository(max_pending=1)
        self.admit_alert(repository)
        before = self.admission_rows()
        with self.assertRaises(OutboxConflictError):
            self.admit_alert(self.admission_repository(max_pending=2), key="other")
        with self.assertRaises(OutboxConflictError):
            self.admit_alert(repository, key="other", provider="discord")
        self.assertEqual(self.admission_rows(), before)

    def test_admission_new_requests_cannot_backdate_but_replay_keeps_original_decision(self):
        repository = self.admission_repository()
        first = self.admit_alert(repository)
        self.admit_alert(repository, key="later", created_at=NOW + timedelta(seconds=1))
        before = self.admission_rows()
        with self.assertRaises(ValueError):
            self.admit_alert(repository, key="backdated", created_at=NOW)
        self.assertEqual(self.admit_alert(repository, created_at=NOW - timedelta(seconds=1)).decision, first.decision)
        self.assertEqual(self.admission_rows(), before)

    def test_admission_transaction_failure_rolls_back_accepted_rejected_and_policy_rows(self):
        transaction = self.storage.transaction
        @contextmanager
        def interrupted():
            with transaction() as connection:
                yield connection
                raise RuntimeError("injected admission failure")
        for policy in (AdmissionPolicy(), AdmissionPolicy(minimum_severity=Severity.CRITICAL)):
            before = self.admission_rows()
            repository = OutboxRepository(self.storage, admission_policy=policy)
            with patch.object(self.storage, "transaction", side_effect=interrupted):
                with self.assertRaises(RuntimeError):
                    self.admit_alert(repository)
            self.assertEqual(self.admission_rows(), before)

    def test_admission_existing_pre_policy_jobs_are_counted_without_fabricating_a_decision(self):
        repository = self.admission_repository(max_per_group=1)
        job = OutboxJob("lab", "telegram-ops-v1", "telegram", snapshot(), RetryPolicy(), NOW, NOW, next_attempt_at=NOW)
        with self.storage.transaction() as connection:
            repository._enqueue(connection, job)
        existing = self.admit_alert(repository)
        self.assertEqual((existing.status, existing.job, existing.decision), ("existing", job, None))
        self.assertIsNone(repository.get_admission(job.job_id, network_scope="lab"))
        self.assertEqual(self.admit_alert(repository, key="new").decision.reason, "group-rate")

    def test_admission_history_is_bounded_scoped_and_omits_rejected_message_bodies(self):
        repository = self.admission_repository(minimum_severity=Severity.CRITICAL)
        self.admit_alert(repository, snapshot=snapshot(message="private-message-body"))
        self.admit_alert(repository, key="second")
        self.admit_alert(repository, network_scope="other")
        records = repository.admission_decisions(network_scope="lab", destination="telegram-ops-v1", limit=1)
        self.assertEqual(len(records), 1)
        self.assertNotIn("private-message-body", str(self.admission_rows()))
        self.assertEqual(repository.due(network_scope="lab", now=NOW), [])
        with patch.object(self.storage, "transaction") as transaction:
            for limit in (0, 101, True, "5"):
                with self.assertRaises(ValueError):
                    repository.admission_decisions(network_scope="lab", limit=limit)
            transaction.assert_not_called()


class TestSQLiteAdmission(AdmissionContract, unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.storage = SQLiteStorage(Path(directory.name) / "admission.db")
        self.storage.initialize()
        self.addCleanup(self.storage.close)

    def independent_storage(self):
        storage = SQLiteStorage(self.storage.database_path); storage.initialize()
        self.addCleanup(storage.close)
        return storage

    def previous_admission_schema(self):
        repository = self.admission_repository()
        job = self.admit_alert(repository).job
        with self.storage.transaction() as connection:
            connection.execute("DROP TABLE notification_remote_bindings")
            connection.execute("DROP TABLE notification_dispatch_cadence")
            connection.execute("DROP TABLE notification_admissions")
            connection.execute("DROP TABLE notification_admission_policies")
            connection.execute("UPDATE storage_metadata SET schema_version=13")
        self.storage.close()
        return job

    def test_admission_upgrade_preserves_old_job_without_policy_or_decision_backfill(self):
        job = self.previous_admission_schema()
        self.storage.initialize()
        repository = self.admission_repository()
        self.assertEqual(repository.get(job.job_id, network_scope="lab"), job)
        self.assertIsNone(repository.get_admission(job.job_id, network_scope="lab"))
        self.assertEqual(repository.admission_decisions(network_scope="lab"), [])

    def test_admission_failed_upgrade_rolls_back_version_thirteen_and_recovers(self):
        from services.storage.migrations import ADMISSION_STATEMENTS
        job = self.previous_admission_schema()
        with patch("services.storage.sqlite.ADMISSION_STATEMENTS", ADMISSION_STATEMENTS + ("INVALID SQL",)):
            with self.assertRaises(StorageInitializationError):
                self.storage.initialize()
        with closing(sqlite3.connect(self.storage.database_path)) as connection:
            self.assertEqual(connection.execute("SELECT schema_version FROM storage_metadata").fetchone()[0], 13)
            self.assertIsNone(connection.execute("SELECT name FROM sqlite_master WHERE name='notification_admissions'").fetchone())
        self.storage.initialize()
        self.assertEqual(self.admission_repository().get(job.job_id, network_scope="lab"), job)
