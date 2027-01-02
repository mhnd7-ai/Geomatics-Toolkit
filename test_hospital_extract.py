import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from xml.parsers.expat import ExpatError
from zipfile import ZipFile

from survey_tools.geo_store import GeoError
from survey_tools.hospital_extract import extract_file, integer, text_cells
from survey_tools.hospital_resolution import compare, context, counts, resolve


class Evidence(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "اختبار.csv"

    def read(self, data, kind="csv", **kw):
        if data:
            self.path.write_text(data, encoding="utf8")
        return list(
            extract_file(self.path, kind=kind, iso3="EGY", source="fixture", **kw)
        )

    def test_quantity(self):
        for s in ("١٬٢٣٤٫٠", "1,234.0", "۱۲۳۴", "१ २३४"):
            self.assertEqual(integer(s), 1234)
        self.assertEqual(integer("1.234,00", ","), 1234)
        for s in ("1.4", "2.12.3", "-1", None, "", "1,22", "1e9", False):
            with self.assertRaises(ValueError):
                integer(s)

    def test_arabic(self):
        a, b = self.read(
            "المحافظة;السنة;المستشفيات الخاصة;أسرة المستشفيات;العيادات\nالقاهرة;٢٠٢٤;٢٦٦;8655;99\nالإسكندرية;٢٠٢٤;..;76;11"
        )
        self.assertEqual(
            (a["category"], a["year"], a["value"], a["column"]),
            ("private", 2024, 266, 3),
        )
        self.assertIsNone(b["value"])
        self.assertEqual(a["review"], "required")

    def test_calendar(self):
        self.assertEqual(
            self.read("Year,Hospitals\n2567,35", calendar="buddhist")[0]["year"], 2024
        )
        (row,) = self.read("Year,Hospitals\n1444,0", calendar="hijri")
        self.assertEqual(
            (row["raw_year"], row["year"], row["value"]), ("1444", None, 0)
        )

    def test_structures(self):
        r = {"Area": "Cairo", "Year": "2024", "Hospitals": 371, "hospital beds": 88}
        for kind, data in [
            ("rest", {"results": [r], "total_count": 1}),
            ("json", [r]),
            ("arcgis", {"features": [{"attributes": r}]}),
            ("ckan", {"success": True, "result": {"records": [r], "total": 1}}),
            ("geojson", {"type": "FeatureCollection", "features": [{"properties": r}]}),
        ]:
            (row,) = self.read(json.dumps(data), kind)
            self.assertEqual((row["value"], row["area"]), (371, "Cairo"))
        with self.assertRaises(ValueError):
            self.read('{"exceededTransferLimit":true,"features":[]}', "arcgis")

    def test_markup(self):
        for kind, data in [
            ("html", "<table><tr><th>病院</th></tr><tr><td>12</td></tr></table>"),
            ("xml", "<data><row><Hospitals>12</Hospitals></row></data>"),
            (
                "sdmx",
                '<Data><Series INDICATOR="Hospitals"><Obs TIME_PERIOD="2024" OBS_VALUE="12"/></Series></Data>',
            ),
        ]:
            (row,) = self.read(data, kind)
            self.assertEqual(row["value"], 12)
        with self.assertRaises((ValueError, ExpatError)):
            self.read("<!DOCTYPE row><row/>", "xml")

    def test_archive(self):
        self.path = self.path.with_suffix(".zip")
        with ZipFile(self.path, "w") as z:
            z.writestr("data.csv", "Year,Hospitals\n2024,17")
        (row,) = self.read(None, None)
        self.assertNotEqual(row["sha256"], row["container_sha256"])
        with ZipFile(self.path, "w") as z:
            z.writestr("../bad.csv", "Hospitals\n3")
        with self.assertRaises(GeoError):
            self.read(None, None)

    def test_excel(self):
        for formula in ("", "<f>SUM(A1:A2)</f>"):
            with ZipFile(self.path, "w") as z:
                z.writestr(
                    "xl/worksheets/sheet1.xml",
                    '<worksheet><row><c r="B1" t="inlineStr"><is><t>Hospitals</t></is></c></row><row r="7"><c r="B7">'
                    + formula
                    + "<v>22</v></c></row></worksheet>",
                )
            if formula:
                with self.assertRaises(ValueError):
                    self.read(None, "xlsx")
            else:
                (row,) = self.read(None, "xlsx")
                self.assertEqual((row["column"], row["row"], row["value"]), (2, 7, 22))

    def test_ocr_header(self):
        line = "Governorates  Oxygen  Nursery | ICU  Beds  Number of Hospitals  المحافظات\nCairo 5446 887 1240 8655 266 القاهرة"
        (row,) = text_cells(96, "ocr-4", line, lambda: None)
        self.assertEqual((row["page"], row["column"], row["raw"]), (96, 6, "266"))

    def test_controls(self):
        total, a, b = self.read(
            "Area,Year,Hospitals\nTotal,2024,13\nA,2024,10\nB,2024,3"
        )
        self.assertTrue(compare(total, [a, b], "AB")["balance"])
        self.assertFalse(compare(total, [a, dict(b, value=8)], "AB")["balance"])
        for rows in ([a], [a, a], [a, dict(b, year=2000)]):
            with self.assertRaises(ValueError):
                compare(total, rows, "AB")
        with self.assertRaises(ValueError):
            compare(total, [a, b], "AB", total)
        self.assertTrue(
            compare(total, [a, b], "AB", dict(total, sha256="other"))["reference_match"]
        )

    def test_identity(self):
        a = {
            "uid": "a",
            "iso3": "EGY",
            "provider": "x",
            "issuer": "authority",
            "facility_id": "001",
            "site_identifier": True,
            "lon": 30,
            "lat": 30,
            "name": "الأمـل",
            "address": "١ شارع",
            "admin": "1",
        }
        b = dict(a, uid="b", provider="y", name="Hope", aliases=["الامل"])
        self.assertEqual(resolve([a, b])["retained"], ["a"])
        c = dict(b, facility_id="002")
        result = resolve([c, a])
        self.assertEqual(len(result["retained"]), 2)
        self.assertIn("name", result["review"][0]["basis"])
        for other in (
            dict(b, lon=31),
            dict(b, site_identifier="false"),
            dict(b, admin="2"),
            dict(b, issuer="other"),
        ):
            self.assertEqual(len(resolve([a, other])["retained"]), 2)
        self.assertEqual(
            len(
                resolve(
                    [
                        dict(a, license_number="1"),
                        dict(b, license_number="1"),
                        dict(c, uid="c", license_number="1"),
                    ]
                )["retained"]
            ),
            3,
        )

    def test_context(self):
        site = {"uid": "A", "lon": 179.9999, "lat": 0}
        x = {
            "uid": "B",
            "lon": -179.9999,
            "lat": 0,
            "kind": "imagery",
            "source": "test",
            "license": "QA",
            "date": "2024",
        }
        rows = list(context([site], [x, dict(x, uid="C", kind="hospital_poi", lon=7)]))
        self.assertEqual(
            [r["status"] for r in rows],
            ["nearby evidence only", "unmatched mapped candidate"],
        )
        with self.assertRaises(ValueError):
            list(context([site], [dict(x, license=None)]))

    def test_tiers(self):
        r = {
            "iso3": "EGY",
            "area": "A",
            "definition": "QA",
            "year": 2024,
            "count": 11,
            "level": "mapped",
            "source": "fixture",
        }
        self.assertIsNone(counts([r])["official"])
        with self.assertRaises(ValueError):
            counts([dict(r, level="official")])
        self.assertEqual(
            counts([r, dict(r, level="official", review="verified", count=8)])[
                "official"
            ],
            8,
        )

    def test_cancel(self):
        def cancel():
            raise InterruptedError()

        with self.assertRaises(InterruptedError):
            self.read("Hospitals\n2", check=cancel)

    def test_scope(self):
        with self.assertRaises(ValueError):
            self.read("ISO3,Hospitals\nUSA,1")
        with self.assertRaises(ValueError):
            self.read("Year,Hospitals\n2020,1,2")
        with self.assertRaises(ValueError):
            self.read("Year,Hospitals\n2020,1", column=3)

    def test_ownership(self):
        from survey_tools.hospital_resolution import reconcile_sectors, review_passes

        t, a, b = self.read(
            "Area,Year,Hospitals,Government hospitals,Private hospitals\nCairo,2024,371,105,266"
        )
        self.assertTrue(reconcile_sectors(t, [a, b], "CAPMAS")["balance"])
        with self.assertRaises(ValueError):
            reconcile_sectors(t, [a, dict(b, category="military")], "x")
        self.assertEqual(
            next(review_passes([a, dict(a, method="ocr-6", value=1)]))["state"],
            "conflict",
        )

    def test_learned_term(self):
        from survey_tools.facility_ai import Centroids

        model = Centroids(
            [
                {"category": c, "name": n + " " + t}
                for c, n in [("hospital", "infirmary"), ("clinic", "dispensary")]
                for t in ("Alpha", "Beta", "Gamma", "Delta", "Omega")
            ],
            lambda: None,
        )
        data = "Year,Infirmary\n2024,1"
        self.assertEqual(self.read(data), [])
        (record,) = self.read(data, model=model)
        self.assertTrue(record["ai"])
        self.assertIn("model suggestion only", record["warnings"])

    def test_text_only_never_runs_ocr(self):
        from unittest.mock import patch

        from survey_tools.hospital_inputs import pdf

        with patch(
            "survey_tools.hospital_inputs.run_tool", side_effect=["Pages: 1", "123"]
        ) as run:
            self.assertEqual(
                list(pdf(self.path, lambda: None, None, "never", "eng")),
                [(1, "pdf-text", "123")],
            )
            self.assertEqual(run.call_count, 2)
