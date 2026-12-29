import unittest

from survey_tools.source_choice import choose, winner


class SelectionTests(unittest.TestCase):
    def pick(self, *rows):
        return choose(dict(enumerate(rows)), True, lambda: None)

    def test_priority(self):
        self.assertEqual(self.pick(dict(official=0, ghsl=10))["source"], "official")
        a = dict(source="official", pinned=False)
        b = dict(source="gpw", pinned=True)
        self.assertEqual(winner([b, a]), a)
        with self.assertRaises(ValueError):
            winner([a, a.copy()])

    def test_comparable_subset(self):
        result = self.pick(dict(official=20, ghsl=18, gpw=30, worldpop=20),
                           dict(ghsl=22, gpw=50))
        self.assertEqual(result["incomplete"], ["official", "worldpop"])
        self.assertEqual(result["scores"]["ghsl"]["wape_pct"], 10)
        self.assertEqual(result["source"], "ghsl")
        zero = self.pick(dict(official=0, gpw=0, ghsl=1), dict(gpw=5, ghsl=4))
        self.assertEqual(zero["source"], "gpw")

    def test_abstain(self):
        for rows in [[], [dict(ghsl=1)], [dict(official=1), dict(gpw=2)],
                     [dict(official=2, ghsl=3, gpw=1), dict(ghsl=1, gpw=4)]]:
            with self.assertRaises(ValueError):
                self.pick(*rows)
