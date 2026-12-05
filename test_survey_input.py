import tempfile
import unittest
from pathlib import Path

from survey_points import read_points


class SurveyInputTests(unittest.TestCase):
    def test_invalid_records(self):
        header = "point_number,easting,northing,elevation\n"
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "points.csv"
            for data in ("", "0,1,2,3", "2147483648,1,2,3", "1,1,2,3\n1,0,0,0",
                         "1,1,2", "1,1,2,3,4", "1,1e-999,2,3", "1,1e999,2,3",
                         "1,nan,2,3", '1,"1,2,3'):
                with self.subTest(data=data):
                    source.write_text(header + data)
                    with self.assertRaises(ValueError):
                        read_points(source)
