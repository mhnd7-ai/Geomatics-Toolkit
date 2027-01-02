import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from survey_tools.coverage_refresh import update
from survey_tools.coverage_world import COUNTRIES
from survey_tools.geo_catalog import filters
from survey_tools.infrastructure_data import (
    ACCESS,
    access,
    mosques,
    needs,
    qatar,
    tourism,
    university_ids,
)


class Infrastructure(unittest.TestCase):
    def setUp(self):
        d = TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)
        self.path = self.root / "source"

    def put(self, data):
        self.path.write_text(json.dumps(data))
        return self.path

    def test_population_percentages(self):
        code = next(iter(ACCESS))
        rows = [
            {
                "countryiso3code": c,
                "date": "2024",
                "value": 42.3,
                "indicator": {"id": code},
            }
            for c in COUNTRIES
        ]
        meta = {"pages": 1, "total": 195, "sourceid": "2"}
        result = access(self.put([meta, rows]), code, lambda: None)
        self.assertEqual(result["EGY"][2024], 42.3)
        for value in [101, -1, False]:
            rows[-1]["value"] = value
            with self.assertRaises(ValueError):
                access(self.put([meta, rows]), code, lambda: None)
        meta["pages"] = 2
        with self.assertRaises(ValueError):
            access(self.put([meta, rows]), code, lambda: None)

    def test_ugc_sector_change(self):
        self.path.write_text(
            """<div id="app" data-page='{"component":"Frontend/UniversityList","props":{"category":{"slug":"private-universities"},"universities":[]}}'></div>"""
        )
        with self.assertRaises(ValueError):
            university_ids(self.path, "public")

    def test_incomplete_and_duplicate(self):
        with self.assertRaises(ValueError):
            qatar(self.put([]))
        with self.assertRaises(ValueError):
            tourism(self.put([]), True)
        rows = [{"year": y, "item": "Mosques", "value": 100} for y in range(2018, 2025)]
        self.assertEqual(len(mosques(self.put(rows))), 7)
        with self.assertRaises(ValueError):
            mosques(self.put(rows + rows))

    def test_registry_not_promoted(self):
        (row,) = needs(
            [
                {
                    "iso3": "EGY",
                    "country": "Egypt",
                    "registry_schools": 19,
                    "hospitals": 100,
                    "hospitals_year": 2014,
                }
            ],
            2026,
        )
        self.assertEqual(row["schools"], "missing")
        self.assertEqual(row["hospitals"], "over five years")

    def test_historical_and_recovery(self):
        for country, expected in (("RWA", 70), ("PSE", 93)):
            settings = {
                "country": country,
                "metric": "facility_counts",
                "offline": True,
            }
            for i in range(2):
                r = update(self.root, self.root / "cache", lambda: None, **settings)
                audit = json.loads((self.root / r["service_report"]).read_bytes())
                (row,) = audit["services"]
                self.assertEqual(row["hospitals"], expected)
                self.assertTrue(r["failures"])
                self.assertEqual(len(audit["refresh_priorities"]), 1)
                if i:
                    self.assertEqual(r["changed"], 0)
                if country == "PSE":
                    self.assertEqual(
                        (row["hospitals_year"], row["schools_year"]), (2022, 2023)
                    )

    def test_source_menu(self):
        from survey_tools.globe import GROUPS, LABELS, TAGS

        self.assertEqual(set(TAGS), set(LABELS))
        self.assertCountEqual(TAGS.keys(), " ".join(g[2] for g in GROUPS).split())
        self.assertTrue(all(name.strip() for name in LABELS.values()))

    def test_tags(self):
        for k, v in [
            ("water_works", "water_works"),
            ("wastewater", "wastewater_plant"),
            ("power_plants", "plant"),
            ("mosques", "mosque"),
            ("churches", "church"),
            ("factories", "works"),
        ]:
            self.assertEqual(filters({"categories": [k]})[0][1], v)
