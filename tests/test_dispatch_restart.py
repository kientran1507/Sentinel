"""Observe a dispatch process exiting between provider acceptance and local completion."""
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from io import StringIO
from unittest.mock import Mock, patch

from services.alerting.dispatch import OutboxDispatcher
from services.storage import DeliveryRepository, OutboxRepository, SQLiteStorage
from tests.test_outbox_models import NOW, snapshot


def dispatch_until_provider_exit(database, receipt):
    class FixtureSender:
        name = "telegram"

        def send(self, alert):
            receipt.write_text(alert.alert_id, encoding="utf-8")
            os._exit(23)  # End only this test child, without unwinding the dispatch stack.

    storage = SQLiteStorage(database)
    storage.initialize()
    dispatcher = OutboxDispatcher(OutboxRepository(storage), network_scope="lab",
                                  destinations={"ops": FixtureSender()}, clock=lambda: NOW)
    dispatcher.poll_configured_destinations()


def minimal_child_environment():
    """PATH only, plus SYSTEMROOT on Windows, where sockets cannot load without it."""
    environment = {"PATH": os.defpath}
    if "SYSTEMROOT" in os.environ:
        environment["SYSTEMROOT"] = os.environ["SYSTEMROOT"]
    return environment


class TestDispatchRestart(unittest.TestCase):
    def test_runtime_stop_during_send_commits_result_and_leaves_next_destination_queued(self):
        from scripts.sentinel import run_runtime

        # Cleanups run last-in-first-out: close the database before removing its directory (Windows locks open files).
        directory = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, directory, ignore_errors=True)
        storage = SQLiteStorage(Path(directory) / "queue.sqlite")
        storage.initialize()
        self.addCleanup(storage.close)
        repo = OutboxRepository(storage)
        jobs = [repo.enqueue(network_scope="lab", destination=label, provider="telegram",
                             snapshot=snapshot(), created_at=NOW) for label in ("first", "next")]
        original = signal.getsignal(signal.SIGTERM)
        first, second = Mock(), Mock()
        first.name = second.name = "telegram"

        def stop_during_send(alert):
            handler = signal.getsignal(signal.SIGTERM)
            self.assertIsNot(handler, original)
            handler(signal.SIGTERM, None)

        first.send.side_effect = stop_during_send
        runtime = Mock()
        runtime.dispatcher = OutboxDispatcher(repo, network_scope="lab", clock=lambda: NOW,
                                              destinations={"first": first, "next": second})
        with patch("scripts.sentinel.configure_logging"), \
                patch("scripts.sentinel.create_runtime", return_value=runtime), \
                patch("scripts.sentinel.time.sleep", side_effect=[None, KeyboardInterrupt]):
            self.assertEqual(run_runtime(StringIO()), 0)
        self.assertIs(signal.getsignal(signal.SIGTERM), original)
        runtime.stop.assert_called_once_with()
        second.send.assert_not_called()
        records = [repo.get(job.job_id, network_scope="lab") for job in jobs]
        self.assertEqual([(job.status.value, job.attempt_count) for job in records],
                         [("sent", 1), ("queued", 0)])

    def test_exit_after_acceptance_preserves_one_attempt_across_worker_restart(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "queue.sqlite"
            receipt = Path(directory) / "accepted.txt"
            storage = SQLiteStorage(database)
            storage.initialize()
            try:
                job = OutboxRepository(storage).enqueue(network_scope="lab", destination="ops",
                            provider="telegram", snapshot=snapshot(), created_at=NOW)
            finally:
                storage.close()

            child = subprocess.run(
                [sys.executable, "-I", "-B", "-c",
                 "import sys; from pathlib import Path; sys.path.insert(0, sys.argv[1]); "
                 "from tests.test_dispatch_restart import dispatch_until_provider_exit; "
                 "dispatch_until_provider_exit(Path(sys.argv[2]), Path(sys.argv[3]))",
                 str(Path(__file__).resolve().parents[1]), str(database), str(receipt)],
                cwd=directory, env=minimal_child_environment(), capture_output=True, text=True, timeout=20,
            )
            self.assertEqual(child.returncode, 23, child.stderr)
            self.assertEqual(receipt.read_text(encoding="utf-8"), job.snapshot.alert_id)

            storage = SQLiteStorage(database)
            storage.initialize()
            try:
                repo = OutboxRepository(storage)
                sender = Mock()
                sender.name = "telegram"
                now = NOW
                worker = OutboxDispatcher(repo, network_scope="lab", destinations={"ops": sender},
                                          clock=lambda: now)
                for seconds, expected in ((1, "in_flight"), (60, "uncertain"), (3600, "uncertain")):
                    with self.subTest(seconds=seconds):
                        now = NOW + timedelta(seconds=seconds)
                        worker.poll_configured_destinations()
                        current = repo.get(job.job_id, network_scope="lab")
                        self.assertEqual((current.status.value, current.attempt_count), (expected, 1))
                        sender.send.assert_not_called()
                attempts = DeliveryRepository(storage).query(network_scope="lab")
                self.assertEqual([(a.attempt_id, a.status.value) for a in attempts],
                                 [(current.active_attempt_id, "started")])
            finally:
                storage.close()
