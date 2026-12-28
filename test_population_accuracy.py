import math
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from survey_tools.population_accuracy import compare


class Accuracy(unittest.TestCase):
    def evaluate(self, rows):
        with TemporaryDirectory() as folder:
            p = Path(folder)/"a.csv"
            p.write_text("code,year,official,worldpop,ghsl,gpw\n"+rows, encoding="utf-8-sig")
            return compare(p,lambda:None)

    def test_zero_and_missing(self):
        g = self.evaluate("A,2020,100,110,90,100\nB,2020,0,2,,5\nC,2020,,8,9,10")["2020"]
        s = g["against_official"]["worldpop"]
        self.assertEqual((s["n"],s["mae"],s["mape_n"],s["mape_pct"],s["wape_pct"]), (2,6,1,10,12))
        self.assertAlmostEqual(s["rmse"],math.sqrt(52))
        self.assertEqual(g["common_sample"]["gpw"]["n"],1)
        self.assertEqual(g["model_pairs"]["gpw_minus_ghsl"]["n"],2)

    def test_invalid(self):
        for row in ["A,2020,1,-1,,", "A,2020,2,nan,,", "A,2020,2,,,\nA,2020,2,,,", "A,2020,,,,"]:
            with self.assertRaises(ValueError):
                self.evaluate(row)
