import unittest
from survey_tools.traverse import adjust_traverse


class TraverseTests(unittest.TestCase):
    def test_angle_correction_and_direction(self):
        legs = [(name, 90.01, 100) for name in "ABCD"]
        for clockwise, expected_x in [(True, 100), (False, -100)]:
            rows, error, fe, fn, length = adjust_traverse(0, 0, 0, legs, clockwise)
            self.assertAlmostEqual(error, .04)
            self.assertAlmostEqual(fe, 0)
            self.assertAlmostEqual(fn, 0)
            self.assertEqual(length, 400)
            self.assertAlmostEqual(rows[1][1][0], expected_x)
            self.assertAlmostEqual(rows[1][1][1], 100)
            self.assertAlmostEqual(rows[1][2][2], 90)
            self.assertEqual(rows[-1][1], (0, 0))

    def test_bad_observations(self):
        for legs in [[("A", 60, 1)] * 3, [("A", 60, 1), ("B", 60, 0), ("C", 60, 1)]]:
            with self.assertRaises(ValueError):
                adjust_traverse(0, 0, 0, legs)
