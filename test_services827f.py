import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from survey_tools.coverage_refresh import update
from survey_tools.coverage_world import COUNTRIES
from survey_tools.geo_store import GeoError, safe_url
from survey_tools.hospital_updates import VIETNAM, vietnam
from survey_tools.service_codes import CODES
from survey_tools.service_feeds import (
    ISO2,
    MUNICIPAL,
    QIDS,
    SCHOOL,
    feeds,
    qatar,
    wikidata,
)
from survey_tools.service_inventory import check_years, school_catalog
from survey_tools.service_publications import _parse_xml, nces


class Services(unittest.TestCase):
    def setUp(self):
        d = TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)
        self.p = self.root / "data"

    def write(self, data):
        self.p.write_text(json.dumps(data))
        return self.p

    def test_global_routes(self):
        self.assertEqual(set(CODES), set(COUNTRIES))
        self.assertEqual((len(QIDS), len(ISO2)), (195, 195))
        for _, _, routes in feeds():
            for url, _, _ in routes:
                self.assertTrue(safe_url(url))
        with self.assertRaises(GeoError):
            safe_url(VIETNAM + "?next=wrong")

    def test_partial_inventory(self):
        with self.assertRaises(ValueError):
            wikidata(
                self.write(
                    {
                        "head": {"vars": ["country", "count"]},
                        "results": {"bindings": []},
                    }
                ),
                "wd_schools",
            )

    def test_xml_and_unreviewed_workbook(self):
        with self.assertRaises(ValueError):
            _parse_xml(b"<!DOCTYPE bad><root/>")
        with self.assertRaises(ValueError):
            nces(self.write({}), lambda: None)

    def test_hospital_bulletin(self):
        s = "Tính đến tháng 10/2024, cả nước có 1.645 bệnh viện, trong đó có 384 bệnh viện ngoài công lập"
        self.p.write_text(s, encoding="utf8")
        self.assertEqual(vietnam(self.p), {("VNM", 2024): 1645})
        self.p.write_text(s.replace("384", "388"), encoding="utf8")
        with self.assertRaises(ValueError):
            vietnam(self.p)

    def test_schools_reconciliation(self):
        local = {(2024, str(i), "a", "public"): 1 for i in range(8)}
        for value, stage, expected in [
            (8, "a", True),
            (8, "b", False),
            (9, "a", False),
        ]:
            national = {(2024, "", stage, "public"): value}
            self.assertEqual(next(check_years(national, local))[-1], expected)
        row = {
            "year": "2023-2024",
            "level_of_education": "a",
            "type_of_school": "public",
            "number_of_schools": 8,
        }
        with self.assertRaises(ValueError):
            qatar(self.write([row, row]), False)

    def test_catalogue_migration(self):
        rows = [
            {
                "dataset_id": s,
                "fields": [
                    {"name": k}
                    for k in (
                        "year",
                        "level_of_education",
                        "type_of_school",
                        "number_of_schools",
                        "municipality",
                    )
                ],
                "metas": {
                    "default": {
                        "publisher": "Ministry of Education and Higher Education",
                        "modified": stamp,
                        "records_count": 10,
                    }
                },
            }
            for s, stamp in (
                (SCHOOL, "2024"),
                (MUNICIPAL, "2024"),
                (SCHOOL + "-2025", "2025"),
            )
        ]
        doc = {"results": rows, "total_count": 3}
        self.assertEqual(school_catalog(self.write(doc))[SCHOOL][1], SCHOOL + "-2025")
        rows[-1]["metas"]["default"]["publisher"] = "unknown"
        self.assertEqual(school_catalog(self.write(doc))[SCHOOL][1], SCHOOL)
        doc["total_count"] = 4
        with self.assertRaises(ValueError):
            school_catalog(self.write(doc))

    def test_offline_refresh(self):
        for _ in range(2):
            result = update(
                self.root,
                self.root / "cache",
                lambda: None,
                country="JOR",
                metric="facility_counts",
                offline=True,
            )
            report = json.loads((self.root / result["service_report"]).read_bytes())
            self.assertEqual(result["review"], 0)
            (jordan,) = report["services"]
            self.assertEqual(jordan["hospitals"], 121)
            self.assertEqual(
                jordan["universities"],
                jordan["public_universities"] + jordan["private_universities"],
            )
            self.assertEqual(jordan["schools"], 7703)
            self.assertNotIn("wd_schools", jordan)

    def test_census_calendar_recovery(self):
        from unittest.mock import patch

        from survey_tools.census_refresh import CALENDAR, discover
        from survey_tools.geo_store import NetworkError

        scope = ("EGY", 1, 2017)

        def fetch(url, path, *args, **kwargs):
            if url != CALENDAR:
                raise NetworkError("offline")
            fields = [
                "Egypt",
                "November 1986",
                "November 1996",
                "December 2006",
                "28 Mar.-26 Apr. 2017",
                last,
            ]
            path.write_text(
                '<div class="row">'
                + "".join(f'<div class="col-md-2">{v}</div>' for v in fields)
            )

        with patch("survey_tools.census_refresh.transfer", fetch):
            for last, expected in [
                ("(28 April 2027)", 2017),
                ("[2025]", 2017),
                ("28 April 2026", None),
                ("invalid", None),
            ]:
                target, info = discover(scope, {scope: ()}, self.root, lambda: None)
                self.assertEqual(target, scope)
                self.assertEqual(info["latest"], expected)
                if expected:
                    self.assertEqual(info["primary"]["status"], "temporary")
                    self.assertEqual(info["catalog"], CALENDAR)
