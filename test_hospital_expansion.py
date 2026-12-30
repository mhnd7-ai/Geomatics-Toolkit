import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from zipfile import ZipFile

from survey_tools.hospital_evidence import (
    GROUPS,
    KENYA_LEVELS,
    directory,
    hospital_levels,
)
from survey_tools.hospital_tables import CATEGORIES, candidates

COLUMNS = {"iso3": "geo", "year": "period", "category": "measure", "value": "n"}
ROW = {"geo": "KEN", "period": 2022, "measure": "H", "n": 912}


class HospitalExpansion(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "fixture"

    def read(self, kind, data):
        if isinstance(data, str):
            self.path.write_text(data, encoding="utf8")
        elif data is not None:
            self.path.write_text(json.dumps(data), encoding="utf8")
        return candidates(self.path, kind, COLUMNS, {"H": "total"}, {}, lambda: None)

    def test_envelopes(self):
        xml = "<row><geo>KEN</geo><period>2022</period><measure>H</measure><n>912</n></row>"
        for kind, data in [
            ("json", [ROW]),
            ("csv", "geo,period,measure,n\nKEN,2022,H,912"),
            ("sdmx-csv", "geo,period,measure,n\nKEN,2022,H,912"),
            ("xml", xml),
            (
                "sdmx",
                '<d:DataSet xmlns:d="urn:test"><Series geo="KEN" measure="H"><Obs period="2022" n="912"/></Series></d:DataSet>',
            ),
            (
                "wfs",
                '<FeatureCollection numberMatched="1"><member>'
                + xml
                + "</member></FeatureCollection>",
            ),
            ("arcgis", {"features": [{"attributes": ROW}]}),
            (
                "geojson",
                {"type": "FeatureCollection", "features": [{"properties": ROW}]},
            ),
            ("rest", {"total_count": 1, "results": [ROW]}),
            ("ckan", {"success": True, "result": {"records": [ROW], "total": 1}}),
        ]:
            with self.subTest(kind=kind):
                self.assertEqual(self.read(kind, data), {("KEN", 2022, "total"): 912})

    def test_xlsx(self):
        xml = "<worksheet><sheetData>"
        for i, values in enumerate((ROW.keys(), ROW.values()), 1):
            xml += (
                "<row>"
                + "".join(
                    f'<c r="{col}{i}" t="inlineStr"><is><t>{v}</t></is></c>'
                    for col, v in zip("ABCD", values)
                )
                + "</row>"
            )
        xml += "</sheetData></worksheet>"
        for unsafe in (False, True):
            with ZipFile(self.path, "w") as book:
                book.writestr(
                    "xl/worksheets/sheet1.xml",
                    xml.replace("<is>", "<f>1</f><is>") if unsafe else xml,
                )
            if unsafe:
                with self.assertRaises(ValueError):
                    self.read("xlsx", None)
            else:
                self.assertEqual(self.read("xlsx", None), {("KEN", 2022, "total"): 912})

    def test_categories_never_sum(self):
        categories = [
            "government",
            "private",
            "military",
            "charitable",
            "university",
            "specialized",
        ]
        self.assertEqual(CATEGORIES, set(categories + ["total"]))
        self.path.write_text(
            json.dumps([dict(ROW, n=1, measure=k) for k in categories])
        )
        result = candidates(
            self.path, "json", COLUMNS, {k: k for k in categories}, {}, lambda: None
        )
        self.assertEqual(len(result), 6)
        self.assertNotIn(("KEN", 2022, "total"), result)
        self.assertEqual(self.read("json", [dict(ROW, n=0)])[("KEN", 2022, "total")], 0)

    def test_reject(self):
        for kind, data in [
            ("json", [ROW, ROW]),
            ("json", [dict(ROW, n=None)]),
            ("json", [dict(ROW, n=-1)]),
            ("json", [dict(ROW, period=3000)]),
            ("json", [dict(ROW, geo="XYZ")]),
            ("rest", {"total_count": 2, "results": [ROW]}),
            ("arcgis", {"exceededTransferLimit": True, "features": []}),
            ("wfs", '<FeatureCollection numberMatched="1"/>'),
            ("xml", "<!DOCTYPE x><row/>"),
            ("csv", "n,n\n1,2"),
            ("ckan", {"success": False}),
            ("geojson", {"type": "FeatureCollection", "features": [], "next": "page"}),
        ]:
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                self.read(kind, data)
        for label in (
            "beds",
            "clinics",
            "facilities",
            "primary care",
            "hospital density",
        ):
            with self.assertRaises(ValueError):
                self.read("json", [dict(ROW, measure=label)])

    def test_reconciliation(self):
        self.assertEqual(sum(directory().values()), 16566)
        self.assertEqual(hospital_levels(KENYA_LEVELS), 912)
        with self.assertRaises(ValueError):
            directory(GROUPS[:-1])
        with self.assertRaises(ValueError):
            hospital_levels(((360, 405, 119, 885), *KENYA_LEVELS[1:]))
