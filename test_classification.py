import itertools
import math
import random
import sys
import unittest
from decimal import Decimal
from fractions import Fraction

from survey_tools.classification import METHODS, classify


def loss(groups):
    # Independent pairwise identity for SSE. No moments, prefix sums or DP.
    return sum(
        Fraction(sum((a - b) ** 2 for a, b in itertools.combinations(g, 2)), len(g))
        for g in groups
    )


def optimum(values, k):
    x = sorted(values)
    splits = [i for i in range(1, len(x)) if x[i - 1] != x[i]]
    return min(
        loss([x[i:j] for i, j in zip((0, *cuts), (*cuts, len(x)))])
        for cuts in itertools.combinations(splits, k - 1)
    )


class ClassificationTests(unittest.TestCase):
    def verify(self, result, data):
        groups = [[] for _ in result.counts]
        edges = result.boundaries
        for value in data:
            matches = [
                i
                for i, (a, b) in enumerate(itertools.pairwise(edges))
                if (a < value or i == 0 and a == value) and value <= b
            ]
            self.assertEqual(len(matches), 1)
            self.assertEqual(result.index(value), matches[0])
            groups[matches[0]].append(value)
        self.assertEqual(tuple(map(len, groups)), result.counts)
        self.assertEqual(sum(result.counts), len(data))
        self.assertEqual(result.index(max(data)), result.effective_classes - 1)
        return groups

    def test_empty_constant(self):
        for method in METHODS[:-1]:
            for data in ([], [None, None], [float("nan")]):
                r = classify(data, method)
                self.assertEqual(r.effective_classes, 0)
                self.assertIsNone(r.mean)
                self.assertIsNone(r.index(0))
                self.assertTrue(r.warnings)
            for data in ([2], [0] * 20, [-4.25] * 3):
                r = classify(data, method)
                self.assertEqual(r.counts, (len(data),))
                self.assertEqual(r.population_stddev, 0)
                self.verify(r, data)
        self.assertEqual(classify([], "manual", 2, breaks=[0]).effective_classes, 0)
        with self.assertRaises(ValueError):
            classify([3, 3], "manual", 2, breaks=[3])

    def test_missing_invalid_and_statistics(self):
        r = classify(
            [None, " ", "0", True, math.nan, math.inf, -math.inf, 0, -2, 4, 6],
            classes=2,
        )
        self.assertEqual((r.valid, r.missing, r.invalid), (4, 2, 5))
        self.assertEqual((r.minimum, r.maximum, r.mean, r.median), (-2, 6, 2, 2))
        self.assertAlmostEqual(r.population_stddev, math.sqrt(10))
        self.assertEqual(r.labels, ("[-2.00, 2.00]", "(2.00, 6.00]"))
        for x in (None, math.nan, math.inf, -3, 7, True):
            self.assertIsNone(r.index(x))

    def test_known_breaks(self):
        r = classify(range(11), "equal_interval", 5)
        self.assertEqual(r.boundaries, (0, 2, 4, 6, 8, 10))
        self.assertEqual(r.counts, (3, 2, 2, 2, 2))
        self.assertEqual(
            classify(range(1, 11), "quantile", 4).boundaries, (1, 3, 5, 8, 10)
        )
        r = classify([1] * 7 + [2, 3, 4], "quantile", 4)
        self.assertEqual(r.boundaries, (1, 1, 2, 4))
        self.assertEqual(r.counts, (7, 1, 2))
        self.assertTrue(r.warnings)
        self.assertEqual(
            classify(range(-7, 12), "pretty", 5).boundaries, (-7, -5, 0, 5, 10, 11)
        )
        r = classify([-5, -3, 3, 5], "standard_deviation", 4, std_interval=0.5)
        self.assertEqual(
            r.boundaries, (-5, -math.sqrt(17) / 2, 0, math.sqrt(17) / 2, 5)
        )
        self.assertEqual(
            classify([-1, 0, 1], "standard_deviation", 3, std_interval=100).counts, (3,)
        )

    def test_manual(self):
        data = [-1, 0, 0, 1.25, 2]
        r = classify(data, "manual", 4, breaks=[0, 0.1, 1.25])
        self.assertEqual(r.counts, (3, 0, 1, 1))
        self.verify(r, data)
        for cuts in (
            None,
            [],
            [0],
            [0, 1, 1.2],
            [0, 0],
            [1, 0],
            [-1, 0],
            [0, 2],
            [0, math.nan],
            [0, math.inf],
            [False, 1],
            [(0, 1), (1, 2)],
            ["0", 1],
        ):
            with self.subTest(cuts=cuts), self.assertRaises(ValueError):
                classify(data, "manual", 3, breaks=cuts)

    def test_parameters(self):
        for kwargs in (
            {"method": "other"},
            {"breaks": []},
            {"classes": 13},
            {"classes": 1},
            {"classes": 2.0},
            {"precision": -1},
            {"precision": 18},
            {"std_interval": 0},
            {"std_interval": math.inf},
        ):
            with self.assertRaises(ValueError):
                classify(range(12), **kwargs)
        self.assertEqual(classify([1, 2], classes=12).effective_classes, 2)

    def test_precision(self):
        data = [0.001, 0.002, 0.003]
        a = classify(data, classes=2, precision=0)
        b = classify(data, classes=2, precision=6)
        self.assertEqual(a.boundaries, b.boundaries)
        self.assertTrue(a.warnings)
        self.assertEqual(b.labels[0], "[0.001000, 0.002000]")
        self.assertEqual(b.counts, (2, 1))

    def test_extreme_values(self):
        for data in (
            [2**62 + i for i in range(8)],
            [-1e300, 1, 2, 3, 4, 1e300],
            [5e-324, 1e-323, 2e-323],
            [0, 1, 2, 3, 4, 1e150],
            [-sys.float_info.max, sys.float_info.max],
        ):
            # Independent pairwise population SD, avoiding float squaring.
            deltas = (
                (Decimal(a) - Decimal(b)) ** 2
                for a, b in itertools.combinations(data, 2)
            )
            expected = float(sum(deltas).sqrt() / len(data))
            for method in METHODS[:-1]:
                r = classify(data, method, 4)
                self.verify(r, data)
                self.assertTrue(math.isclose(r.population_stddev, expected))
        self.assertEqual(
            classify([2**62 + i for i in range(8)], classes=4).counts, (2, 2, 2, 2)
        )

    def test_exact_jenks(self):
        rng = random.Random(112)
        for data in [
            [0, 1, 2],
            [1, 1, 1, 4, 5, 6, 8],
            [10**17 + i for i in (0, 2, 3, 7, 20)],
        ] + [[rng.randrange(-5, 8) for _ in range(9)] for _ in range(50)]:
            for k in range(2, min(5, len(set(data))) + 1):
                r = classify(data, "jenks", k)
                self.assertEqual(r.status, "exact")
                self.assertEqual(loss(self.verify(r, data)), optimum(data, k))
        self.assertEqual(classify([0, 1, 2], "jenks", 2).counts, (1, 2))

    def test_bounded_jenks(self):
        self.assertFalse(classify(range(512), "jenks", 3).approximate)
        data = list(range(513)) + [12] * 300 + [10000000]
        r = classify(data, "jenks", 5)
        self.assertTrue(r.approximate and r.warnings)
        self.assertEqual(r.counts[-1], 1)
        self.assertEqual(r, classify(reversed(data), "jenks", 5))
        self.verify(r, data)

    def test_reordered(self):
        data = [i / 7 for i in range(-100, 100)] + [0] * 91
        for method in METHODS:
            for k in range(2, 13):
                kwargs = {"breaks": list(range(k - 1))} if method == "manual" else {}
                result = classify(data, method, k, **kwargs)
                self.assertEqual(result, classify(reversed(data), method, k, **kwargs))
                self.verify(result, data)

    def test_cancel(self):
        def stop():
            raise InterruptedError

        for method in METHODS[:-1]:
            with self.assertRaises(InterruptedError):
                classify(range(9999), method, check=stop)
        calls = 0

        def check():
            nonlocal calls
            calls += 1
            if calls == 9:
                raise InterruptedError

        with self.assertRaises(InterruptedError):
            classify(range(512), "jenks", 12, check=check)

    def test_adjacent_values(self):
        high = 1.0
        low = math.nextafter(high, 0)
        self.assertEqual(classify([low, high], classes=2).counts, (1, 1))
        for v in (2**52, 2**62, -(2**62)):
            self.assertEqual(classify([v + 1], classes=2).median, v + 1)
            self.assertEqual(classify([v, v + 1], classes=2).counts, (1, 1))

    def test_adaptive_labels(self):
        fit = classify([-0.0001, 0, 0.0001], classes=2, precision=0)
        self.assertEqual(fit.precision, 4)
        self.assertEqual(fit.labels, ("[-0.0001, 0.0000]", "(0.0000, 0.0001]"))
        tiny = classify([0, 5e-324, 1e-323], "manual", 2, breaks=[5e-324])
        self.assertIn("5e-324", tiny.labels[0])
        self.assertIn("round-trip", " ".join(tiny.warnings))
        single = classify([0, 1, 1, 1], "quantile", 2)
        self.assertEqual(single.effective_classes, 1)
        self.assertIn("one effective class", " ".join(single.warnings))
        empty = classify([0, 10], "manual", 3, breaks=[1, 2])
        self.assertIn("empty", empty.labels[1])
        self.assertIn("1-based): 2", " ".join(empty.warnings))
