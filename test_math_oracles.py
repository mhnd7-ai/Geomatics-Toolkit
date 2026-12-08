"""Independent numerical checks of the surveying mathematics.

Every expected value comes from a different method than the code under test: exact rational
arithmetic, closed-form geometry, the Kruger series for the transverse Mercator projection, or
hand-worked trigonometry. Nothing here compares a function with itself.
"""
import csv
import math
import random
import subprocess
import sys
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

from field_exchange import degrees_minutes, reduce_shots
from surveying import azimuth, distance, forward, polygon_area
from survey_tools.resection import solve

ROOT = Path(__file__).resolve().parent


def english(en, ar):
    return en


class PlanarGeometryTests(unittest.TestCase):
    def test_azimuth_quadrants_and_axes(self):
        cases = {(0, 1): 0, (1, 1): 45, (1, 0): 90, (1, -1): 135, (0, -1): 180,
                 (-1, -1): 225, (-1, 0): 270, (-1, 1): 315}
        for (dx, dy), expected in cases.items():
            self.assertAlmostEqual(azimuth((10, 10), (10 + dx, 10 + dy)), expected, places=10)

    def test_forward_inverts_azimuth_and_distance(self):
        rng = random.Random(20261207)
        for _ in range(500):
            start = (rng.uniform(1e5, 9e5), rng.uniform(0, 1e7))
            length, bearing = rng.uniform(0.001, 5000), rng.uniform(0, 360)
            end = forward(start, length, bearing)
            self.assertAlmostEqual(distance(start, end), length, delta=1e-7)
            difference = (azimuth(start, end) - bearing + 180) % 360 - 180
            self.assertLess(abs(difference), 1e-7)

    def test_area_matches_exact_rational_shoelace_at_utm_scale(self):
        rng = random.Random(7)
        for _ in range(100):
            # Vertices on a 1 mm grid at UTM-sized offsets; fractions give the exact area.
            ring = [(777000 + rng.randrange(0, 50000) / 1000, 3456000 + rng.randrange(0, 50000) / 1000)
                    for _ in range(rng.randrange(3, 9))]
            exact = abs(sum(Fraction(x1).limit_denominator(1000) * Fraction(y2).limit_denominator(1000)
                            - Fraction(x2).limit_denominator(1000) * Fraction(y1).limit_denominator(1000)
                            for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]))) / 2
            self.assertAlmostEqual(polygon_area(ring), float(exact), delta=1e-6)

    def test_area_is_independent_of_direction_and_start_vertex(self):
        ring = [(500000, 4000000), (500300, 4000100), (500250, 4000400), (500010, 4000300)]
        base = polygon_area(ring)
        self.assertAlmostEqual(polygon_area(ring[::-1]), base, places=6)
        self.assertAlmostEqual(polygon_area(ring[2:] + ring[:2]), base, places=6)

    def test_degenerate_inputs_are_rejected(self):
        with self.assertRaises(ValueError):
            azimuth((1, 1), (1, 1))
        with self.assertRaises(ValueError):
            polygon_area([(0, 0), (1, 1)])
        with self.assertRaises(ValueError):
            forward((0, 0), -1, 0)


class ResectionOracleTests(unittest.TestCase):
    @staticmethod
    def readings(station, controls, orientation_deg, clockwise=True):
        rows = []
        for x, y in controls:
            bearing = math.degrees(math.atan2(x - station[0], y - station[1]))
            reading = bearing - orientation_deg
            rows.append((x, y, (reading if clockwise else -reading) % 360))
        return rows

    def test_random_geometries_recover_station_and_orientation(self):
        rng = random.Random(11)
        solved = 0
        for _ in range(300):
            station = (rng.uniform(4e5, 6e5), rng.uniform(3e6, 4e6))
            controls = [(station[0] + rng.uniform(-1500, 1500), station[1] + rng.uniform(-1500, 1500))
                        for _ in range(3)]
            orientation = rng.uniform(0, 360)
            try:
                position, found, *_ = solve(self.readings(station, controls, orientation), english)
            except ValueError:
                continue    # ill-conditioned draws (near the danger circle) are refused, never wrong
            solved += 1
            self.assertLess(math.dist(position, station), 5e-3, (station, controls))
            self.assertLess(abs((found - orientation + 180) % 360 - 180), 1e-4)
        self.assertGreater(solved, 250)

    def test_counter_clockwise_readings_are_refused(self):
        station = (500000.0, 3400000.0)
        controls = [(500800.0, 3400900.0), (501200.0, 3399700.0), (499300.0, 3400400.0)]
        with self.assertRaises(ValueError):
            solve(self.readings(station, controls, 40.0, clockwise=False), english)

    def test_station_on_circumcircle_is_a_danger_circle(self):
        controls = [(0.0, 0.0), (100.0, 0.0), (0.0, 100.0)]
        centre, radius = (50.0, 50.0), math.hypot(50, 50)
        station = (centre[0] + radius * math.cos(math.radians(200)), centre[1] + radius * math.sin(math.radians(200)))
        with self.assertRaisesRegex(ValueError, "Danger circle|weak"):
            solve(self.readings(station, controls, 12.0), english)

    def test_collinear_controls_are_refused(self):
        with self.assertRaises(ValueError):
            solve(self.readings((10, 50), [(0, 0), (50, 0), (100, 0)], 0), english)


class TotalStationOracleTests(unittest.TestCase):
    HEADER = "point_number,station_e,station_n,station_z,instrument_h,prism_h,azimuth_deg,zenith_deg,slope_m\n"

    def reduce(self, *lines):
        with tempfile.TemporaryDirectory() as tmp:
            source, target = Path(tmp) / "in.csv", Path(tmp) / "out.csv"
            source.write_text(self.HEADER + "\n".join(lines) + "\n", encoding="utf-8")
            reduce_shots(source, target)
            with target.open(newline="") as stream:
                return [list(map(float, row[1:])) for row in list(csv.reader(stream))[1:]]

    def test_hand_worked_shots(self):
        rows = self.reduce(
            "1,1000,2000,10,1.5,1.5,0,90,100",           # due north, level
            "2,1000,2000,10,1.5,1.5,90,90,100",          # due east, level
            "3,1000,2000,10,1.5,1.5,180,90,100",
            "4,1000,2000,10,1.5,1.5,270,90,100",
            "5,1000,2000,10,1.5,1.5,45,90,100",
            "6,1000,2000,10,1.2,2.2,0,0,10",             # straight up
            "7,1000,2000,10,1.2,2.2,0,180,10",           # straight down
            "8,1000,2000,10,0,0,30,60,200",              # 60 deg zenith, 200 m slope
        )
        expected = [
            (1000, 2100, 10), (1100, 2000, 10), (1000, 1900, 10), (900, 2000, 10),
            (1000 + 100 * math.sin(math.radians(45)), 2000 + 100 * math.cos(math.radians(45)), 10),
            (1000, 2000, 10 + 1.2 + 10 - 2.2), (1000, 2000, 10 + 1.2 - 10 - 2.2),
            (1000 + 200 * math.sin(math.radians(60)) * 0.5, 2000 + 200 * math.sin(math.radians(60)) * math.sqrt(3) / 2,
             10 + 200 * 0.5),
        ]
        for got, want in zip(rows, expected):
            for g, w in zip(got, want):
                self.assertAlmostEqual(g, w, places=5)

    def test_invalid_shots_are_refused_with_line_numbers(self):
        for bad in ("1,1000,2000,10,1.5,1.5,360,90,10", "1,1000,2000,10,1.5,1.5,10,181,10",
                    "1,1000,2000,10,1.5,1.5,10,90,0", "1,1000,2000,10,-1,1.5,10,90,10",
                    "1,1000,2000,10,1.5,1.5,10,90,nan", "0,1000,2000,10,1.5,1.5,10,90,10"):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "Line 2"):
                self.reduce(bad)


class NmeaTests(unittest.TestCase):
    def test_textbook_gga_example(self):
        # The widely published sample $GPGGA,123519,4807.038,N,01131.000,E,... carries checksum 47.
        body = "GPGGA,123519,4807.038,N,01131.000,E,1,08,0.9,545.4,M,46.9,M,,"
        checksum = 0
        for char in body:
            checksum ^= ord(char)
        self.assertEqual(f"{checksum:02X}", "47")
        self.assertAlmostEqual(degrees_minutes("4807.038", "N", True), 48 + 7.038 / 60, places=8)
        self.assertAlmostEqual(degrees_minutes("01131.000", "E", False), 11 + 31 / 60, places=8)
        self.assertLess(degrees_minutes("4807.038", "S", True), 0)

    def test_out_of_range_coordinates_are_refused(self):
        for args in (("9100.000", "N", True), ("4860.000", "N", True), ("18100.000", "E", False),
                     ("4807.038", "E", True), ("480.7038", "N", True)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                degrees_minutes(*args)


def kruger_utm(lon_deg, lat_deg, central_deg):
    """Transverse Mercator on WGS84 via the Kruger n-series (Karney 2011, order 4), UTM scale."""
    a, f = 6378137.0, 1 / 298.257223563
    n = f / (2 - f)
    big_a = a / (1 + n) * (1 + n**2 / 4 + n**4 / 64)
    alpha = [n / 2 - 2 * n**2 / 3 + 5 * n**3 / 16 + 41 * n**4 / 180,
             13 * n**2 / 48 - 3 * n**3 / 5 + 557 * n**4 / 1440,
             61 * n**3 / 240 - 103 * n**4 / 140,
             49561 * n**4 / 161280]
    phi, dlam = math.radians(lat_deg), math.radians(lon_deg - central_deg)
    c = 2 * math.sqrt(n) / (1 + n)
    t = math.sinh(math.atanh(math.sin(phi)) - c * math.atanh(c * math.sin(phi)))
    xi = math.atan2(t, math.cos(dlam))
    eta = math.atanh(math.sin(dlam) / math.hypot(t, 1))
    easting = eta + sum(a_j * math.cos(2 * j * xi) * math.sinh(2 * j * eta) for j, a_j in enumerate(alpha, 1))
    northing = xi + sum(a_j * math.sin(2 * j * xi) * math.cosh(2 * j * eta) for j, a_j in enumerate(alpha, 1))
    return 500000 + 0.9996 * big_a * easting, 0.9996 * big_a * northing


class ProjectionOracleTests(unittest.TestCase):
    def test_utm_zone_36_matches_independent_kruger_series(self):
        from pyproj import Transformer
        transformer = Transformer.from_crs(4326, 32636, always_xy=True)
        worst = 0.0
        for lon in (30.5, 31.2357, 32.0, 33.0, 33.9, 35.5):
            for lat in (0.0, 10.0, 24.0889, 30.0444, 45.0, 60.0):
                east, north = transformer.transform(lon, lat)
                oracle_e, oracle_n = kruger_utm(lon, lat, 33.0)
                worst = max(worst, abs(east - oracle_e), abs(north - oracle_n))
        self.assertLess(worst, 2e-3, f"worst disagreement {worst:.6f} m")

    def test_central_meridian_and_equator_anchors(self):
        self.assertEqual(kruger_utm(33.0, 0.0, 33.0), (500000.0, 0.0))
        east, north = kruger_utm(33.0, 30.0, 33.0)
        self.assertEqual(east, 500000.0)
        # On the central meridian northing is 0.9996 x the meridian arc, here integrated numerically
        # (Simpson's rule on the meridional radius of curvature) as a third, unrelated method.
        a, e2 = 6378137.0, 2 * (1 / 298.257223563) - (1 / 298.257223563) ** 2
        steps = 2000
        radius = lambda phi: a * (1 - e2) / (1 - e2 * math.sin(phi) ** 2) ** 1.5
        h = math.radians(30.0) / steps
        arc = (radius(0) + radius(math.radians(30.0)) + sum(
            (4 if i % 2 else 2) * radius(i * h) for i in range(1, steps))) * h / 3
        self.assertAlmostEqual(north, 0.9996 * arc, delta=1e-4)

    def test_command_line_tool_agrees_with_the_oracle(self):
        out = subprocess.run([sys.executable, str(ROOT / "coordinate_transform.py"), "EPSG:4326", "EPSG:32636",
                              "31.2357", "30.0444"], check=True, capture_output=True, text=True).stdout.split()
        oracle = kruger_utm(31.2357, 30.0444, 33.0)
        self.assertAlmostEqual(float(out[0]), oracle[0], delta=2e-3)
        self.assertAlmostEqual(float(out[1]), oracle[1], delta=2e-3)

    def test_round_trip_is_sub_millimetre(self):
        from pyproj import Transformer
        forward_t = Transformer.from_crs(4326, 32636, always_xy=True)
        back = Transformer.from_crs(32636, 4326, always_xy=True)
        for lon, lat in ((31.2357, 30.0444), (32.8998, 24.0889), (35.0, 5.0)):
            lon2, lat2 = back.transform(*forward_t.transform(lon, lat))
            self.assertAlmostEqual(lon2, lon, places=9)
            self.assertAlmostEqual(lat2, lat, places=9)


if __name__ == "__main__":
    unittest.main()
