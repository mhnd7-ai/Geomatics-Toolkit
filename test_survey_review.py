import csv
import tempfile
import unittest
from pathlib import Path

from compare_surveys import compare_surveys
from surveying import azimuth, polygon_area


class SurveyReviewTests(unittest.TestCase):
    def test_small_projected_parcel(self):
        x, y = 500000, 3456000
        ring = [(x, y), (x + .01, y), (x + .01, y + .01), (x, y + .01)]
        for vertices in (ring, list(reversed(ring)), ring + ring[:1]):
            self.assertAlmostEqual(polygon_area(vertices), .0001, places=10)

    def test_same_horizontal_position(self):
        with self.assertRaises(ValueError):
            azimuth([1, 2], (1, 2))

    def test_inclusive_horizontal_tolerance(self):
        header = "point_number,easting,northing,elevation\n"
        with tempfile.TemporaryDirectory() as directory:
            old, new, report = (Path(directory) / name for name in ("old", "new", "report"))
            old.write_text(header + "1,0,0,0\n2,0,0,0\n")
            new.write_text(header + "1,0.09,0.4,0\n2,0.090000000000001,0.4,0\n")
            compare_surveys(old, new, report, .41, 0)
            with report.open() as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual([r["status"] for r in rows], ["within", "review"])
            self.assertEqual(float(rows[0]["horizontal_m"]), .41)

    def test_repeat_survey(self):
        header = 'point_number,easting,northing,elevation\n'
        with tempfile.TemporaryDirectory() as tmp:
            old, new, report = (Path(tmp) / n for n in ('old.csv', 'new.csv', 'report.csv'))
            old.write_text(header + '1,700000,0,2\n2,0,0,0\n3,0,0,5\n5,0,0,0\n')
            new.write_text(header + '4,0,0,0\n3,0,0,4.96\n1,700000.03,.04,2.02\n5,.06,0,0\n')
            compare_surveys(old, new, report, .05, .02)
            with report.open() as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual([r['status'] for r in rows], ['within', 'missing', 'review', 'new', 'review'])
            self.assertEqual(float(rows[0]['horizontal_m']), .05)
            self.assertEqual(float(rows[2]['delta_z_m']), -.04)
            with self.assertRaises(FileExistsError):
                compare_surveys(old, new, report, .05, .02)
