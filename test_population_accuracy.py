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

    def test_coverage_scenario(self):
        with TemporaryDirectory() as folder:
            p = Path(folder)/"input.csv"
            header = "code,year,official,worldpop,ghsl,gpw,worldpop_coverage,ghsl_coverage,gpw_coverage\n"
            for invalid in ["0", "-1", "1.1", "nan", "", "inf"]:
                p.write_text(header+f"A,2020,1,1,1,1,{invalid},1,1")
                with self.assertRaises(ValueError):
                    compare(p, lambda:None)
            p.write_text(header+"A,2020,10,0,8,5,0.9,1,1\nB,2020,20,22,23,24,1,1,1\nA,2025,10,,8,9,,1,1")
            result = compare(p, lambda:None)
            year = result["2020"]
            self.assertEqual(year["common_codes"],["B"])
            self.assertEqual(year["absolute_error_lower_bounds"]["worldpop"]["mae"],1)
            self.assertEqual(year["absolute_error_lower_bounds"]["ghsl"]["mae"],2.5)
            self.assertEqual(year["against_official"]["worldpop"]["n"],1)
            self.assertEqual(year["common_pairs"]["ghsl_minus_worldpop"]["bias"],1)
            self.assertEqual(year["masked_as_zero_scenario"]["scores"]["worldpop"]["mae"],6)
            self.assertEqual(result["2025"]["masked_as_zero_scenario"]["codes"],[])

    def test_native_weight_pairs(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)/"weights.csv"
            header = ("code,year,official,worldpop,ghsl,gpw,worldpop_valid,worldpop_all,"
                      "ghsl_valid,ghsl_all,gpw_valid,gpw_all\n")
            for pair in ("0,0", "2,1", "1,inf", "nan,1", ",1", "1,", ","):
                path.write_text(header+"A,2020,0,,0,,,,"+pair+",,")
                with self.assertRaises(ValueError):
                    compare(path, lambda:None)
            path.write_text(header+"A,2020,0,,0,,,,1.25,1.25,,\nB,2020,5,,2,,,,1.24,1.25,,")
            result = compare(path, lambda:None)["2020"]
            self.assertEqual(result["complete_counts"], {"A":{"ghsl":0}, "B":{}})
            self.assertEqual(result["against_official"]["ghsl"]["n"],1)

    def test_boundary_intersection_and_identity(self):
        with TemporaryDirectory() as folder:
            old, new = [Path(folder)/n for n in ("old.csv","new.csv")]
            header = "code,year,official,worldpop,ghsl,gpw\n"
            new.write_text(header+"01,2020,100,99,90,103\n02,2020,10,8,8,10")
            for bad in ("1,2020,100", "01,2015,100", "01,2020,101", "01,2020,"):
                old.write_text(header+bad+",120,80,90\n02,2020,10,,11,10")
                with self.assertRaises(ValueError):
                    compare(new,lambda:None,old)
            old.write_text(header+"02,2020,10,,11,10\n01,2020,100,120,80,90")
            review = compare(new,lambda:None,old)["2020"]["boundary_review"]
            self.assertEqual(review["common_codes"],["01"])
            self.assertEqual(review["by_source"]["ghsl"]["codes"],["01","02"])
            scores = review["common_sample"]["worldpop"]
            self.assertEqual((scores["before"]["mae"],scores["after"]["mae"]),(20,1))
