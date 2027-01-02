import importlib.util
import json
import os
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

spec = importlib.util.spec_from_file_location(
    "desktop_process", Path(__file__).parent / "tests/desktop_process.py"
)
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)
LOG = "Ran 99 tests in 4s\n\nOK\nDESKTOP_ASSERTIONS_DONE\nQGIS_ABOUT_TO_QUIT\n"


class DesktopVerdict(unittest.TestCase):
    def test_shutdown_contract(self):
        for log, code, expected in [
            (LOG, 0, True),
            (LOG, -11, False),
            (LOG, 139, False),
            (LOG, 3221225477, False),
            ("", 0, False),
            (LOG.split("QGIS_ABOUT")[0], 0, False),
            (LOG.replace("99", "0"), 0, False),
            (LOG.replace("OK", "FAILED"), 0, False),
            (
                LOG.replace("DESKTOP_ASSERTIONS_DONE", "Unloaded plugin. PASSED"),
                0,
                False,
            ),
        ]:
            with self.subTest(code=code, log=log), TemporaryDirectory() as temp:
                root = Path(temp)
                (root / "desktop.txt").write_text(log)
                self.assertEqual(probe.verify(root, code), expected)

    @unittest.skipUnless(os.name == "posix", "POSIX process group")
    def test_after_marker_failure_and_timeout(self):
        for end, timeout in [
            ("raise SystemExit(139)", False),
            ("import signal; signal.pause()", True),
        ]:
            with TemporaryDirectory() as temp:
                root = Path(temp)
                script = f"from pathlib import Path; Path({str(root / 'desktop.txt')!r}).write_text({LOG!r}); {end}"
                cmd = [sys.executable, "-c", script]
                self.assertFalse(probe.launch(root, cmd, 2))
                info = json.loads((root / "process.json").read_text())
                self.assertTrue(info["cleanup"])
                self.assertEqual(info["timeout"], timeout)
                if not timeout:
                    self.assertEqual(info["exit_code"], 139)
                with self.assertRaises(FileExistsError):
                    probe.launch(root, cmd, 1)
