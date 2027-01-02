"""Native worker lifecycle tests without downloading models."""

import subprocess
import sys
import unittest
from unittest.mock import Mock, call

from survey_tools.document_provider import LocalModels


class WorkerTeardown(unittest.TestCase):
    def test_normal_eof_and_repeat_cleanup(self):
        with LocalModels(lambda: None) as worker:
            proc = worker.proc = subprocess.Popen(
                [sys.executable, "-I", "-c", "import sys; sys.stdin.read()"],
                stdin=subprocess.PIPE,
            )
            worker.stop()
            worker.stop()
            self.assertEqual(proc.returncode, 0)
            self.assertTrue(proc.stdin.closed)
        self.assertFalse(worker.directory.exists())

    def test_stuck_worker_deadlines(self):
        worker = LocalModels(lambda: None)
        proc = worker.proc = Mock()
        proc.wait.side_effect = [subprocess.TimeoutExpired("worker", 2), -9]
        worker.stop()
        proc.kill.assert_called_once_with()
        self.assertEqual(proc.wait.call_args_list, [call(timeout=2), call(timeout=5)])
        self.assertIsNone(worker.proc)
