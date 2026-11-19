"""Real command-runner failure boundaries; no database or external source."""
import subprocess
import sys
import unittest
from concurrent.futures import TimeoutError as FutureTimeoutError
from unittest.mock import patch

from services.telemetry.commands import SourceUnavailable, read_command


class TestCommandRunnerContract(unittest.TestCase):
    def test_command_failures_have_narrow_safe_types_and_reaped_children(self):
        cases = (
            ("print('x' * 1024)", {"max_bytes": 16}, SourceUnavailable, "output_limit"),
            ("import sys; sys.stderr.write('fixture-private-canary')", {}, SourceUnavailable, "command_diagnostic"),
            ("import sys; sys.stderr.write('fixture-private-canary'); sys.exit(3)", {}, SourceUnavailable, "command_failed"),
            ("import time; time.sleep(10)", {"timeout": 0.1}, FutureTimeoutError, None),
        )
        real_popen = subprocess.Popen
        for program, settings, error_type, reason in cases:
            with self.subTest(reason=reason or "timeout"):
                children = []

                def popen(*args, **kwargs):
                    child = real_popen(*args, **kwargs)
                    children.append(child)
                    return child

                with patch("services.telemetry.commands.subprocess.Popen", side_effect=popen):
                    with self.assertRaises(error_type) as caught:
                        read_command([sys.executable, "-c", program], **settings)
                self.assertEqual(len(children), 1)
                self.assertIsNotNone(children[0].returncode)
                self.assertTrue(children[0].stdout.closed)
                self.assertTrue(children[0].stderr.closed)
                self.assertNotIn("fixture-private-canary", str(caught.exception))
                if reason is not None:
                    self.assertEqual(str(caught.exception), reason)


if __name__ == "__main__":
    unittest.main()
