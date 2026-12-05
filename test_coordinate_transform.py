import subprocess
import sys
import unittest
from pathlib import Path


def transform(source, target, x, y):
    script = Path(__file__).with_name("coordinate_transform.py")
    return subprocess.run([sys.executable, str(script), source, target, str(x), str(y)],
                          text=True, capture_output=True)


class CoordinateTransformTests(unittest.TestCase):
    def test_utm_central_meridian(self):
        for source, target, point, expected in [
            ("4326", "32636", (33, 0), (500000, 0)),
            ("32736", "4326", (500000, 10000000), (33, 0)),
        ]:
            with self.subTest(target=target):
                result = transform(source, target, *point)
                self.assertEqual(result.returncode, 0, result.stderr)
                x, y = map(float, result.stdout.split())
                self.assertAlmostEqual(x, expected[0], places=6)
                self.assertAlmostEqual(y, expected[1], places=6)

    def test_invalid_coordinates_and_crs(self):
        for source, x, y in [("4326", "nan", 0), ("4326", 0, "inf"),
                             ("4326", 0, 91), ("EPSG:0", 0, 0)]:
            with self.subTest(source=source, x=x, y=y):
                result = transform(source, "3857", x, y)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "")
                self.assertIn("error:", result.stderr)
