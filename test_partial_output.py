"""A failed write must not leave a partial output file behind."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import compare_surveys
import survey_points

SOURCE = Path(__file__).resolve().parent / "examples" / "survey_points.csv"


class PartialOutputTests(unittest.TestCase):
    def test_cad_export_removes_partial_file(self):
        real_open = Path.open

        def failing_open(path, mode="r", *args, **kwargs):
            handle = real_open(path, mode, *args, **kwargs)
            if mode == "x":
                def fail(_):
                    raise OSError("disk full")
                handle.write = fail
            return handle

        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "points.txt"
            with patch.object(Path, "open", failing_open), self.assertRaises(OSError):
                survey_points.write_cad_points(SOURCE, target, "autocad")
            self.assertFalse(target.exists())

    def test_comparison_removes_partial_report(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "report.csv"
            with patch.object(compare_surveys, "write_report", side_effect=OSError("disk full")), \
                    self.assertRaises(OSError):
                compare_surveys.compare_surveys(SOURCE, SOURCE, target, 0.01, 0.01)
            self.assertFalse(target.exists())


if __name__ == "__main__":
    unittest.main()
