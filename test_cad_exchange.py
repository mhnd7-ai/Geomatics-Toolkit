import csv
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent


class CadExchangeTests(unittest.TestCase):
    def test_command_line_exports_on_paths_with_spaces(self):
        expected = {
            "autocad": [
                ["777000.125", "3456000.5", "12.75"],
                ["777020.125", "3456010.5", "13.15"],
                ["777045.625", "3456032.25", "-0.25"],
            ],
            "civil3d": [
                ["101", "3456000.5", "777000.125", "12.75", "Control A"],
                ["102", "3456010.5", "777020.125", "13.15", "Control B"],
                ["103", "3456032.25", "777045.625", "-0.25", "Check C"],
            ],
        }
        with tempfile.TemporaryDirectory(prefix="survey export ") as directory:
            for target, rows in expected.items():
                with self.subTest(target=target):
                    path = Path(directory) / f"{target} points.csv"
                    command = [sys.executable, str(ROOT / "survey_points.py"), target,
                               str(ROOT / "examples" / "survey_points.csv"), str(path)]
                    subprocess.run(command, check=True, capture_output=True)
                    with path.open(encoding="utf-8", newline="") as stream:
                        self.assertEqual(list(csv.reader(stream)), rows)
