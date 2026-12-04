"""Exercise bounded_output's drain, overflow, timeout and exit-status paths."""

import importlib.util
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

SOURCE = Path(__file__).resolve().parents[1] / "scripts" / "secret_gate.py"
SPEC = importlib.util.spec_from_file_location("secret_gate_under_test", SOURCE)
secret_gate = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(secret_gate)

ECHO = (
    "import sys; data = sys.stdin.buffer.read(); "
    "sys.stdout.buffer.write(b'<' + data + b'>')"
)
FLOOD = "import sys; sys.stdout.buffer.write(b'x' * 4096)"
SLEEPER = "import time; time.sleep(30)"
FAILING = "import sys; sys.exit(7)"


class BoundedOutputTests(unittest.TestCase):
    def test_small_stdin_is_echoed_to_stdout(self):
        output = secret_gate.bounded_output(
            [sys.executable, "-c", ECHO],
            "Probe",
            10.0,
            1024,
            cwd=None,
            env=None,
            data=b"synthetic-bytes",
        )
        self.assertIsInstance(output, bytes)
        self.assertEqual(b"<synthetic-bytes>", output)

    def test_output_over_limit_raises_gate_error(self):
        with self.assertRaises(secret_gate.GateError) as caught:
            secret_gate.bounded_output(
                [sys.executable, "-c", FLOOD],
                "Probe",
                10.0,
                32,
                cwd=None,
                env=None,
                data=None,
            )
        self.assertEqual("Probe: output exceeds 32 bytes", str(caught.exception))

    def test_direct_child_timeout_raises_timeout_expired(self):
        with self.assertRaises(subprocess.TimeoutExpired) as caught:
            secret_gate.bounded_output(
                [sys.executable, "-c", SLEEPER],
                "Probe",
                0.5,
                1024,
                cwd=None,
                env=None,
                data=None,
            )
        self.assertEqual(0.5, caught.exception.timeout)

    def test_nonzero_exit_raises_called_process_error(self):
        with self.assertRaises(subprocess.CalledProcessError) as caught:
            secret_gate.bounded_output(
                [sys.executable, "-c", FAILING],
                "Probe",
                10.0,
                1024,
                cwd=None,
                env=None,
                data=None,
            )
        self.assertEqual(7, caught.exception.returncode)

    def _record_spawned_child(self):
        """Wrap Popen so the test holds the exact child bounded_output spawned."""
        recorded = []
        real_popen = secret_gate.subprocess.Popen

        def recording(*args, **kwargs):
            child = real_popen(*args, **kwargs)
            recorded.append(child)
            return child

        patcher = mock.patch.object(
            secret_gate.subprocess, "Popen", side_effect=recording
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        return recorded

    def test_timeout_child_is_reaped_before_cleanup(self):
        recorded = self._record_spawned_child()
        try:
            with self.assertRaises(subprocess.TimeoutExpired):
                secret_gate.bounded_output(
                    [sys.executable, "-c", SLEEPER],
                    "Probe",
                    0.5,
                    1024,
                    cwd=None,
                    env=None,
                    data=None,
                )
            self.assertTrue(recorded, "bounded_output never started a child")
            self.assertIsNotNone(
                recorded[0].returncode, "timed-out child was not waited for"
            )
        finally:
            for child in recorded:
                if child.returncode is None:
                    child.kill()
                    child.wait()

    def test_overflow_child_is_reaped_before_cleanup(self):
        recorded = self._record_spawned_child()
        try:
            with self.assertRaises(secret_gate.GateError):
                secret_gate.bounded_output(
                    [sys.executable, "-c", FLOOD],
                    "Probe",
                    10.0,
                    32,
                    cwd=None,
                    env=None,
                    data=None,
                )
            self.assertTrue(recorded, "bounded_output never started a child")
            self.assertIsNotNone(
                recorded[0].returncode, "overflowed child was not waited for"
            )
        finally:
            for child in recorded:
                if child.returncode is None:
                    child.kill()
                    child.wait()


if __name__ == "__main__":
    unittest.main()
