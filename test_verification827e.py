import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from survey_tools.coverage_world import COUNTRIES
from survey_tools.facility_ai import Centroids, tokens
from survey_tools.facility_indicators import integrate
from survey_tools.geo_store import GeoError, safe_url
from survey_tools.official_watch import Directory, watch
from survey_tools.sentinel_review import quality, scenes, search_url


class Verification(unittest.TestCase):
    def test_languages(self):
        rows = [
            {"name": n + " " + k, "category": k}
            for n in ("Alpha", "Beta", "Gamma")
            for k in ("hospital", "school")
        ]
        model = Centroids(rows, lambda: None)
        self.assertEqual(tokens("مَـدْرَسَة"), tokens("مدرسة"))
        self.assertNotEqual(tokens("பள்ளி"), tokens("பள்ள"))
        for name in ("HÔPITAL", "مُستَشْفَى", "Krankenhaus", "மருத்துவமனை", "රෝහල"):
            self.assertEqual(model.predict(name)["suggestion"], "hospital")
        self.assertIsNone(model.predict("University Hospital"))
        self.assertIsNone(model.predict("Escuela Hospital"))

    def test_quality(self):
        self.assertTrue(quality([4, 4, 5, 6, 8], 4))
        self.assertFalse(quality([4, 4, 5, 6, 8], 8))
        self.assertFalse(quality([4, 4, 5, 8, 9], 4))
        self.assertFalse(quality([], 5))

    def test_bounds(self):
        safe_url(search_url([(-0.02, -0.05)]))
        for points in ([], [(2, 4), (2.2, 4)], [(0, 85)], [(1, 2)] * 501):
            with self.assertRaises(ValueError):
                search_url(points)
        with self.assertRaises(GeoError):
            safe_url(search_url([(1, 1)]) + "&redirect=other")

    def test_asset_identity(self):
        row = {
            "id": "S2A_36RTV_20251118_0_L2A",
            "collection": "sentinel-2-l2a",
            "properties": {
                "datetime": "2025-11-18T00:00:00Z",
                "eo:cloud_cover": 2,
                "proj:epsg": 32636,
            },
            "assets": {
                "visual": {"href": "https://example.com/TCI.tif"},
                "scl": {"href": "https://example.com/SCL.tif"},
            },
        }
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / "scene"
            p.write_text(json.dumps({"type": "FeatureCollection", "features": [row]}))
            with self.assertRaises(ValueError):
                scenes(p)

    def test_office_fallback(self):
        parser = Directory()
        parser.feed(
            '<li class="leaf"><strong>Egypt</strong><a href="javascript:void(0)">no</a><a href="https://example.org">yes</a></li>'
        )
        self.assertEqual(parser.links, {"EGY": {"https://example.org"}})
        audit = {
            "countries": [{"iso": k} for k in COUNTRIES],
            "failures": [],
            "receipts": {},
        }
        with patch("survey_tools.official_watch.retrieve", return_value=(None, None)):
            watch(None, audit, lambda: None)
        rows = audit["official_watch"]
        self.assertEqual(len(rows), 195)
        self.assertEqual(sum(r["status"] == "context only" for r in rows), 5)
        self.assertTrue(all(r["available"] == 0 for r in rows))

    def test_uis_alternative(self):
        recorded = []

        def load(k, url, kind, parse):
            if k == "SCHBSP.1.WWATA" and "&end=" in url:
                return {("EGY", 2019): 0}, {}
            return {}

        integrate(load, lambda m, c, v: recorded.append((m, c, v)), {})
        self.assertEqual(
            recorded,
            [
                (
                    "primary_schools_drinking_water_pct",
                    "SCHBSP.1.WWATA",
                    {("EGY", 2019): 0},
                )
            ],
        )
