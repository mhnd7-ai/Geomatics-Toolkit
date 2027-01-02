import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from survey_tools.coverage_refresh import INDICATORS, selected
from survey_tools.facility_ai import Centroids, reconcile
from survey_tools.facility_indicators import FIELDS, parse
from survey_tools.facility_sources import site


def check():
    pass


class Review(unittest.TestCase):
    def setUp(self):
        self.a = site("reg:1", "Nile Hospital", "hospital", 179.99995, 10, "registry")
        self.b = dict(self.a, uid="osm:2", lon=-179.99995, provider="OSM HOT")

    def test_antimeridian_preference(self):
        for pair in ([self.a, self.b], [self.b, self.a]):
            kept, merged = reconcile(pair, check)
            self.assertEqual(kept, [self.a])
            self.assertEqual(merged[0]["removed"], self.b)

    def test_multiple_candidates(self):
        for rows in (
            [self.a, self.b, dict(self.b, uid="3")],
            [self.b, self.a, dict(self.a, uid="4")],
        ):
            review = []
            self.assertEqual(reconcile(rows, check, review), (rows, []))
            self.assertIn("ambiguous", {r["reason"] for r in review})

    def test_protected(self):
        for edit in (
            {"category": "unknown", "suggestion": "hospital"},
            {"category": "clinic"},
            {"postcode": "3"},
            {"provider": "registry"},
            {"name": "Nile Clinic"},
        ):
            rows = [dict(self.a, postcode="2"), dict(self.b, **edit)]
            review = []
            self.assertEqual(reconcile(rows, check, review), (rows, []))
            self.assertTrue(review)
        rows = [dict(s, name="Hospital") for s in [self.a, self.b]]
        self.assertEqual(reconcile(rows, check), (rows, []))

    def test_multilingual(self):
        rows = [
            {"name": a + " " + b, "category": c}
            for a, c in [("مدرسة", "school"), ("مستشفى", "hospital")]
            for b in ("الشمس", "النيل", "النور")
        ]
        model = Centroids(rows * 2, check)
        self.assertEqual(model.support["hospital"], 3)
        self.assertEqual(model.predict("مُستشفى الأمل")["suggestion"], "hospital")
        for name in ("", "123", "unseen"):
            self.assertIsNone(model.predict(name))
        self.assertIsNone(Centroids(rows[:3], check).predict("مدرسة النيل"))

    def test_indicators(self):
        for key, metric in FIELDS.items():
            self.assertIn(metric, INDICATORS)
            self.assertTrue(selected(key, "EGY", metric))
            self.assertFalse(selected(key, "EGY", "hospitals"))
        with TemporaryDirectory() as d:
            p = Path(d) / "sample"
            code = "SCHBSP.1.WELEC"
            row = {
                "indicatorId": code,
                "geoUnit": "EGY",
                "year": 2020,
                "magnitude": None,
                "value": 0,
            }
            p.write_text(json.dumps({"records": [row]}))
            self.assertEqual(parse(p, code)[0][("EGY", 2020)], 0)
            for bad in (
                row,
                dict(row, year=2021, value=101),
                dict(row, indicatorId="x"),
            ):
                p.write_text(json.dumps({"records": [row, bad]}))
                with self.assertRaises(ValueError):
                    parse(p, code)
