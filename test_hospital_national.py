import json
import unittest

from scripts.hospital_discovery import discover
from scripts.hospital_review import BASE, ROOT, by_iso, compare, review
from survey_tools.coverage_refresh import selected
from survey_tools.hospital_national import BDI_AREAS, integrate, provinces, reconcile


class NationalHospitalTests(unittest.TestCase):
    def test_frozen_dossiers(self):
        a = by_iso(ROOT / "hospitalA/matrix/hospital_matrix.json")
        b = by_iso(BASE / "matrix/hospital_matrix.json")
        compare(a, b)
        for iso, row in b.items():
            doc = json.loads(
                (BASE / "countries" / (iso + ".json")).read_text(encoding="utf8")
            )
            self.assertEqual(doc["accepted_evidence"], row)
            self.assertTrue(doc["queries"])
            self.assertEqual(doc["review"]["classification"], review(row))
            if not a[iso]["hospitals"]:
                self.assertTrue(
                    any("before:2021" in q["query"] for q in doc["queries"])
                )
        self.assertEqual(review(b["IND"]), "CONFLICT")
        self.assertEqual(review(b["ZMB"]), "OFFICIAL_DERIVED")
        self.assertEqual(review(b["KIR"]), "HISTORICAL")
        self.assertEqual(b["THA"]["hospitals"], "")

    def test_no_loss_or_downgrade(self):
        a = by_iso(ROOT / "hospitalA/matrix/hospital_matrix.json")
        b = by_iso(BASE / "matrix/hospital_matrix.json")
        for k, v in (
            ("scope", "mapped"),
            ("year", 2026),
            ("hospitals", ""),
            ("publisher", "secondary"),
        ):
            with self.assertRaises(ValueError):
                compare(a, dict(b, EGY={**b["EGY"], k: v}))
        with self.assertRaises(ValueError):
            compare(a, dict(b, IND=dict(b["IND"], hospitals=0)))

    def test_provinces(self):
        def aggregate(rows, y=2020, reported=149):
            return reconcile(
                BDI_AREAS,
                rows,
                iso="BDI",
                year=y,
                partition="INSBU-4.04",
                definition="Hôpitaux",
                reported=reported,
            )

        r = provinces(2020)
        self.assertEqual(aggregate(r[::-1]), 149)
        self.assertEqual(
            [x["value"] for x in r if x["code"] == "Bujumbura-Mairie"], [39]
        )
        for y, expected, reported in [
            (2021, 175, 176),
            (2022, 227, 246),
            (2023, 220, 278),
        ]:
            self.assertEqual(aggregate(provinces(y), y, None), expected)
            with self.assertRaises(ValueError):
                aggregate(provinces(y), y, reported)
        for items in (r[:-1], r + [r[0]], provinces(2023)):
            with self.assertRaises(ValueError):
                aggregate(items)
        for key, value in (
            ("value", None),
            ("value", False),
            ("value", -1),
            ("partition", "other"),
            ("definition", "beds"),
            ("iso3", "TZA"),
        ):
            with self.assertRaises(ValueError):
                aggregate([{**r[0], key: value}] + r[1:])

    def test_history_and_scope(self):
        received = []
        integrate(
            lambda key: selected(key, "STP", "hospitals"),
            lambda m, k, d: received.append(d),
            {"receipts": {}},
            lambda: None,
        )
        self.assertEqual(received, [{("STP", year): 2 for year in range(2015, 2023)}])

    def test_discovery(self):
        u = "https://example.org/"
        self.assertEqual(
            discover(
                u,
                '<a href="/a">المستشفيات</a><a href="https://other.org/health">health</a><a href="/?token=q">hospital</a>',
            ),
            [u + "a"],
        )
        self.assertEqual(
            discover(
                u, "<urlset><url><loc>https://example.org/archive</loc></url></urlset>"
            ),
            [u + "archive"],
        )
        for term in [
            "hôpitaux",
            "hospitales",
            "hospitali",
            "sykehus",
            "病院",
            "医院",
            "병원",
            "المستشفيات",
            "بیمارستان",
            "अस्पताल",
            "হাসপাতাল",
            "โรงพยาบาล",
            "bệnh",
        ]:
            self.assertEqual(
                discover(
                    u, json.dumps({"data": [{"title": term + " viện", "url": "/x"}]})
                ),
                [u + "x"],
            )
