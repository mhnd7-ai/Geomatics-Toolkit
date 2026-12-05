import math
import unittest
from itertools import permutations

from survey_tools.resection import solve


def observations(station, controls, orientation):
    return [(x, y, (math.degrees(math.atan2(x-station[0], y-station[1])) - orientation) % 360)
            for x, y in controls]


def english(en, ar):
    return en


class ResectionTests(unittest.TestCase):
    def test_station_and_orientation_all_orders(self):
        controls = [(501000, 3400000), (501300, 3400700), (500000, 3400500)]
        for station in [(500500, 3400500), (499850, 3399700)]:
            for rows in permutations(observations(station, controls, 297.3)):
                position, orientation, *_ = solve(rows, english)
                self.assertLess(math.dist(position, station), 1e-6)
                self.assertAlmostEqual(orientation, 297.3, places=8)

    def test_danger_circle(self):
        rows = observations((10, 10), [(0, 0), (10, 0), (0, 10)], 32)
        with self.assertRaisesRegex(ValueError, "Danger circle"):
            solve(rows, english)

    def test_invalid_inputs(self):
        for rows in [[], [(0, 0, 10), (1, 1, 20), (2, 2, 30)],
                     [(0, 0, 0), (1, 0, 0), (0, 1, 0)], [(math.nan, 1, 2)] * 3]:
            with self.assertRaises(ValueError):
                solve(rows, english)
