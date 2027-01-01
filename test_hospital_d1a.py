"""Structural fixtures. Labels from D are deliberately absent."""

import unittest
from types import SimpleNamespace

from qa.phase4c4.hospital_e1r_benchmark import matches_method
from survey_tools.hospital_columns import narrative, ownership, period, series
from survey_tools.hospital_semantics import Word, indicator, norm
from survey_tools.ocr_engine import is_header_text, parse_numeric_value
from survey_tools.ocr_layout import cross_check


def row(*items):
    return [Word(s, i * 100, 5, 70, 20) for i, s in enumerate(items)]


class HospitalD1A(unittest.TestCase):
    def test_method(self):
        for prefix in ("ocr-", ""):
            self.assertTrue(matches_method(prefix + "tesseract-psm4", "enhanced"))
            self.assertTrue(matches_method(prefix + "tesseract-psm4", "tesseract-psm4"))
            self.assertFalse(
                matches_method(prefix + "tesseract-psm4", "tesseract-psm6")
            )
        self.assertFalse(matches_method("pdf-text", "enhanced"))

    def test_dates(self):
        self.assertEqual(period("=. ٣١.١٢.٢٠١٦"), "2016")
        self.assertEqual(period("2018-19"), "2018-19")
        self.assertEqual(period("31.02.2019"), "")
        self.assertEqual(norm("\uf032\uf030\uf031\uf035"), "2015")

    def test_annual(self):
        data = [
            row("Year", "Beds", "Hospitals"),
            row("2017", "340", "12"),
            row("2018", "560", "17"),
        ]
        self.assertEqual(
            [(r["raw_year"], r["raw"]) for r in series(data, 3, "fixture")],
            [("2017", "12"), ("2018", "17")],
        )
        data[0] = row("Year", "Hospitals", "per", "population")
        self.assertFalse(list(series(data, 3, "fixture")))

    def test_owners(self):
        title = row("Hospitales", "según", "dependencia", "Año", "2017")
        h = row("Privados", "TOTAL", "Públicos")
        data = list(ownership([title, h, row("12", "15", "3")], 2, "fixture"))
        self.assertFalse(data)
        h = [Word(w.text, w.x + 100, 5, 70, 20) for w in h]
        data = list(ownership([title, h, row("Total", "12", "14", "3")], 2, "fixture"))
        self.assertEqual(len(data), 3)
        self.assertTrue(all(r["quarantine"] for r in data))

    def test_narrative(self):
        s = "In 2012–13 there were 17 private hospitals in Example"
        self.assertEqual(
            next(narrative([row(*s.split())], 1, "fixture"))["raw_year"], "2012–13"
        )
        self.assertFalse(
            list(
                narrative(
                    [row(*s.replace("in Example", "per city").split())], 1, "fixture"
                )
            )
        )

    def test_corroboration(self):
        cases = [
            SimpleNamespace(
                layout={
                    "alternatives": ["Lake", "Island"],
                    "adjacent_beds": b,
                    "quarantine": "conflict",
                },
                original_raw_text="7",
            )
            for b in ["25", "32"]
        ]
        self.assertFalse(cross_check(cases, "Lake 32 7\nIsland 26 7", 8))
        self.assertFalse(cross_check(cases, "Lake 32 7\nIsland 25 7\nLake 32 7", 8))
        self.assertTrue(cross_check(cases, "Lake 32 7\nIsland 25 7", 8))
        self.assertEqual([x.administrative_area for x in cases], ["Island", "Lake"])

    def test_headers(self):
        for token in ("Krankenhäuser", "Hôpitaux", "病院", "Hospitales", "المستشفيات"):
            self.assertTrue(is_header_text(token), token)
        for token in ("Camas", "病床", "Betten"):
            self.assertEqual(indicator(token, structured=True), "beds")
        self.assertFalse(is_header_text("hospitality"))

    def test_numbers(self):
        for s in ["12,34", "20%", "A47", "1.3.2", "123-45", "2015–16"]:
            self.assertIsNone(parse_numeric_value(s), s)
        self.assertEqual(parse_numeric_value("۱٬۲۰۳٫۵"), 1203.5)
        self.assertEqual(parse_numeric_value("1.203,5", ","), 1203.5)
        self.assertEqual(parse_numeric_value("٠"), 0)
