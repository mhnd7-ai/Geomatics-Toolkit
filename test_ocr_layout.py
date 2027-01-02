"""Independent constructed coordinates. No reference population or facility data."""

from types import SimpleNamespace
from unittest import TestCase

from survey_tools.ocr_engine import (
    BoundingBox,
    OCRLine,
    OCRWord,
    Table,
    TableCell,
    create_extraction_candidate,
    normalize_egypt_governorate_name,
)
from survey_tools.ocr_layout import (
    Gazetteer,
    consolidate,
    egypt,
    key,
    layout,
    reconcile,
    timeline,
)


def line(*texts):
    return OCRLine(
        [
            OCRWord(t, 0.95, BoundingBox(i * 100, 0, 20, 10))
            for i, t in enumerate(texts)
            if t
        ],
        BoundingBox(0, 0, 600, 10),
    )


def candidate(name, value, page=1):
    scope = "total" if name == "Total" else "region"
    c = create_extraction_candidate(
        Table([]),
        TableCell(1, 1, str(value), str(value)),
        None,
        None,
        {"iso3": "EGY", "page": page, "area": name, "year": 2023, "sha256": "one"},
    )
    c.validation_results["layout"] = {
        "table_number": "3",
        "scope": scope,
        "sector": "government",
    }
    return c


class LayoutTests(TestCase):
    def test_bidi(self):
        self.assertEqual(key("\u200fالمَنُوفِيـة ۱٢"), key("المنوفيه 12"))
        for raw, canonical in [
            ("سيناء شمال", "North Sinai"),
            ("South of Sinaa", "South Sinai"),
            ("سويف بني", "Beni Suef"),
            ("Port Said", "Port Said"),
            ("El Wadi El Gidid", "El Wadi El Gidid"),
            ("Red Sea", "Red Sea"),
            ("Luxur", "Luxor"),
            ("الشّرقيّة", "Sharkia"),
            ("القليوبية", "Kalyoubia"),
            ("المنوفية", "Menoufia"),
            ("البحيرة", "Behera"),
        ]:
            with self.subTest(raw=raw):
                self.assertEqual(normalize_egypt_governorate_name(raw), canonical)
        for raw in (
            "Sinai",
            "Sinaa",
            "سيناء",
            "North",
            "South",
            "جنوب",
            "شمال",
            "North South Sinai",
        ):
            self.assertFalse(egypt().resolve(raw)[0])
        self.assertFalse(egypt().resolve("North Sinai", "جنوب سيناء")[0])
        self.assertFalse(egypt().resolve("Red Sea", "مطروح")[0])

    def test_fuzzy_and_tied(self):
        gaz = Gazetteer(
            [("Granada", "Granada"), ("Springfield", "One"), ("Springfield", "Two")]
        )
        self.assertEqual(gaz.resolve("Granadaa")[0], "Granada")
        self.assertFalse(gaz.resolve("Springfield")[0])

    def test_rows(self):
        heading = line("Region", "Clinics", "Beds", "Hospitals")
        rows = [
            heading,
            line("Total", "٢٢", "١٠٠", "۳"),
            line("North"),
            line("Sinai", "5", "50", "1"),
            heading,
            line("South Sinai", "17", "50", "2"),
            line("Source", "3", "4", "5"),
        ]
        output = layout(SimpleNamespace(lines=rows), "EGY")
        self.assertEqual(
            [(t[4], key(t[2].text)) for t in output],
            [("Total", "3"), ("North Sinai", "1"), ("South Sinai", "2")],
        )
        rows[0] = line("Region", "Clinics", "Beds", "Hospital beds")
        self.assertFalse(layout(SimpleNamespace(lines=rows), "EGY"))

    def test_year_gaps(self):
        rows = [
            line("Designação", "٢٠١٩", "۲۰۲۰", "2021"),
            line("Hospitais", "4", "", "5"),
            line("Hospital beds", "7", "2", "9"),
        ]
        self.assertEqual(
            [(r[5], r[2].text) for r in timeline(rows)], [("2019", "4"), ("2021", "5")]
        )

    def test_duplicate_trail_conflicts_and_incomplete_scope(self):
        a = candidate("Cairo", 2)
        b = candidate("Cairo", 2, page=2)
        c = candidate("Cairo", 3, page=3)
        total = candidate("Total", 2)
        kept = list(consolidate([a, b, c, total]))
        self.assertEqual(kept, [a, c, total])
        self.assertEqual(a.validation_results["repeated_evidence"][0]["page_number"], 2)
        reconcile(kept)
        self.assertIn("quarantine", a.validation_results)
        self.assertIn("incomplete", total.validation_results["reconciliation"])

    def test_partition_mismatch(self):
        from survey_tools.ocr_engine import EGYPT_GOVERNORATES_AR_TO_EN

        areas = set(EGYPT_GOVERNORATES_AR_TO_EN.values())
        total = candidate("Total", len(areas) + 1)
        records = [candidate(k, 1) for k in areas] + [total]
        reconcile(records)
        self.assertEqual(total.validation_results["reconciliation"], "conflict")
        self.assertTrue(all("quarantine" in c.validation_results for c in records))
