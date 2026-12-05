import csv
import tempfile
import unittest
from pathlib import Path

from arcgis_pro.elevation_audit import write_elevation_report


class ElevationAuditTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "audit.csv"

    def test_signed_difference_boundary_and_missing_elevations(self):
        rows = [(1, 12, 12.02), (2, -4.03, -4), (3, 0.04, 0),
                (4, None, 0), (5, 0, float("nan"))]
        counts = write_elevation_report(rows, self.path, 0.02)
        self.assertEqual(counts, {"within": 1, "review": 2, "missing": 2})
        with self.path.open(encoding="utf-8-sig") as stream:
            records = list(csv.DictReader(stream))
        self.assertEqual([r["geometry_minus_attribute"] for r in records],
                         ["-0.02", "-0.03", "0.04", "", ""])
        self.assertEqual(records[3]["geometry_z"], "")

    def test_invalid_tolerance_and_existing_report(self):
        for value in [-1, float("nan"), float("inf")]:
            with self.assertRaises(ValueError):
                write_elevation_report([], self.path, value)
        self.assertFalse(self.path.exists())
        self.path.write_text("existing")
        with self.assertRaises(FileExistsError):
            write_elevation_report([], self.path, 0)
        self.assertEqual(self.path.read_text(), "existing")

    def test_cursor_failure_removes_partial_report(self):
        def interrupted():
            yield 1, 1, 1
            raise RuntimeError("Cursor error")
        with self.assertRaises(RuntimeError):
            write_elevation_report(interrupted(), self.path, 0)
        self.assertFalse(self.path.exists())
