"""Synthetic layouts. These are not international reference answers."""

import unittest

from survey_tools.hospital_discovery import classify
from survey_tools.hospital_semantics import (
    Word,
    box,
    date_info,
    indicator,
    interpret,
    owners,
    scope,
)


def grid(*rows):
    return [
        Word(w, 1000 + i * 1300, 200 + j * 240, 400, 100)
        for j, row in enumerate(rows)
        for i, w in enumerate(row.split())
    ]


class DiscoveryTests(unittest.TestCase):
    def test_missing_header(self):
        records, _ = interpret(grid("Hospitals 0 35"), 1, "ocr-discovery")
        self.assertEqual(
            [(r["raw"], r["observed_year"]) for r in records],
            [("0", None), ("35", None)],
        )

    def test_bilingual_year_strip(self):
        for label in ("Hospitals", "Hôpitaux", "Hospitais", "المستشفيات"):
            records, _ = interpret(
                grid("Year 2021 2022", label + " ۱۳ ١٢", "Beds 60 75", "Source 50 20"),
                1,
                "pdf-native",
            )
            self.assertEqual(
                [(r["raw"], r["observed_year"]) for r in records],
                [("۱۳", 2021), ("١٢", 2022)],
            )
            self.assertTrue(all(r["table_box"] and r["cell_box"] for r in records))

    def test_orientation(self):
        original = grid("Year 2016 2017", "Hospitals 2 3")
        for turns in range(4):
            words = original
            for _ in range((-turns) % 4):
                words = [w.turn() for w in words]
            readings, _ = interpret(words, 2, "pdf-native", turns)
            self.assertEqual(
                [r["cell_box"] for r in readings], [box([w]) for w in words[-2:]]
            )

    def test_scope(self):
        self.assertEqual(scope("National total"), "national")
        self.assertEqual(scope("Subtotal"), "subtotal")
        self.assertEqual(scope("Total"), "total")
        for label, kind in (
            ("Military", "military"),
            ("خاص", "private"),
            ("Universitário", "university"),
            ("public", "government"),
        ):
            self.assertEqual(owners(label), [kind])

    def test_indicators(self):
        for label in (
            "lits",
            "beds",
            "عيادات",
            "pharmacies",
            "مراكز",
            "laboratoires",
            "physicians",
            "per capita",
            "emergency",
            "%",
            "medical establishments",
            "admissions",
        ):
            self.assertNotEqual(indicator("Hospitals " + label), "hospital", label)

    def test_date_types(self):
        for label, kind, n in (
            ("١٤٣٩ هـ", "hijri", 1439),
            ("۱۴۳۹", "ambiguous", None),
            ("۲۰۲۴", "gregorian", 2024),
            ("FY 2019/20", "fiscal", None),
            ("2018–2022", "range", None),
        ):
            self.assertEqual(date_info(label), (kind, n))
        records, _ = interpret(
            grid("Published 2025", "Region Hospitals Beds", "West 7 50"),
            1,
            "pdf-native",
        )
        self.assertIsNone(records[0]["observed_year"])
        self.assertEqual(records[0]["publication_date_label"], "2025")

    def test_page_continuation(self):
        rows, state = interpret(
            grid("Region Hospitals Beds", "West 13 20", "East 12 19"), 1, "pdf-native"
        )
        self.assertEqual([r["raw"] for r in rows], ["13", "12"])
        records, _ = interpret(grid("North 18 15"), 2, "pdf-native", previous=state)
        self.assertEqual(
            [(r["raw"], r["rule"]) for r in records], [("18", "continuation")]
        )
        self.assertFalse(
            interpret(grid("North 18 15 3"), 2, "pdf-native", previous=state)[0]
        )

    def test_content(self):
        self.assertEqual(classify(grid("Chart 5"))["kind"], "chart")
        self.assertEqual(
            classify(grid("Year 2021 2022", "Hospitals 3 4"))["kind"], "table"
        )
        self.assertEqual(classify(grid("Only prose"))["kind"], "prose")

    def test_adjacent_sector_is_not_section(self):
        rows, _ = interpret(
            grid(
                "Region Hospitals Specialized Hospitals", "West 13 2 5", "East 10 1 4"
            ),
            1,
            "pdf-native",
        )
        self.assertTrue(rows)
        self.assertEqual(rows[0]["ownership"], [])
        self.assertNotIn("government", owners("Publication"))

    def test_visual_order_arabic_caption(self):
        rows, _ = interpret(
            grid(
                "لودجلا تايفشتسملا عاطقلا صاخلا",
                "Year Hospitals Beds",
                "١٤١٧هـ 22 145",
                "١٤١٨هـ 25 160",
            ),
            1,
            "pdf-native",
        )
        self.assertTrue(rows)
        self.assertEqual(rows[-1]["ownership"], ["private"])
