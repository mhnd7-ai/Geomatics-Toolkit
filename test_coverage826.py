import csv
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from survey_tools.coverage_editions import EDITIONS, JORDAN, PROVINCES, edition
from survey_tools.coverage_matrix import EXTRA, MAPPED, NAMES, candidates
from survey_tools.coverage_review import labels, leads
from survey_tools.coverage_series import americas, eurostat, singapore
from survey_tools.coverage_world import COUNTRIES, METRICS


class Discovery(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_reviewed_editions(self):
        self.assertEqual(tuple(map(sum, zip(*PROVINCES.values()))), (2636, 519))
        self.assertEqual(
            tuple(map(sum, zip(*JORDAN.values()))), (16325, 120, 18, 70, 32)
        )
        for _, _, _, _, digest, stats in EDITIONS.values():
            p = self.root / "modified.pdf"
            p.write_bytes(b"%PDF-different")
            with self.assertRaises(ValueError):
                edition(p, digest, stats, lambda: None)

    def test_hdx(self):
        rows = [
            {"name": s, "groups": [{"name": "bra"}]}
            for s in ("hospital-list", "../x", "hotosm_bra")
        ]
        self.assertEqual(
            candidates(rows),
            {"BRA": ["https://data.humdata.org/dataset/hospital-list"]},
        )

    def test_local_leads(self):
        for word in (
            "مُستَشْفَى",
            "Hospitals",
            "Hôpitaux",
            "Hospitales",
            "Hospital",
            "Ospedali",
            "Krankenhäuser",
            "医院",
            "病院",
            "Rumah Sakit",
        ):
            self.assertIn("hospitals", labels(word))
        for ext, text in (
            ("csv", "facility\n医院"),
            ("json", '{"features":[{"attributes":{"x":"Hospital"}}]}'),
            ("geojson", '{"features":[{"properties":{"kind":"Hôpital"}}]}'),
            ("html", "<tr><td>Ospedali</td></tr>"),
            ("sdmx", '<Obs name="مستشفى"/>'),
            ("gml", "<member>Hospital</member>"),
        ):
            p = self.root / ("تقرير." + ext)
            p.write_text(text, encoding="utf8")
            (row,) = leads(p, lambda: None)
            self.assertEqual(row["status"], "manual review only")
        p.write_text('<!DOCTYPE t [<!ENTITY foo "x">]><t/>')
        with self.assertRaises(ValueError):
            list(leads(p, lambda: None))

    def test_json_stat(self):
        p = self.root / "sample.json"
        dims = {
            "freq": ["A"],
            "unit": ["NR"],
            "geo": ["FR", "FR10"],
            "time": ["2022", "2023"],
        }
        obj = {
            "source": "ESTAT",
            "label": "Available beds in hospitals by NUTS 2 region",
            "id": list(dims),
            "size": [1, 1, 2, 2],
            "dimension": {
                k: {
                    "category": {
                        "index": {v: i for i, v in enumerate(vs)},
                        "label": dict(zip(vs, vs)),
                    }
                }
                for k, vs in dims.items()
            },
            "value": {"0": 31, "2": 4, "3": 0},
            "status": {"3": "e"},
        }
        p.write_text(json.dumps(obj))
        self.assertEqual(
            [(r["iso"], r["year"], r["value"], r["flag"]) for r in eurostat(p)],
            [("FRA", 2022, 31, ""), ("FRA", 2023, 0, "e")],
        )
        obj["dimension"]["unit"]["category"]["index"] = {"RATE": 0}
        p.write_text(json.dumps(obj))
        with self.assertRaises(ValueError):
            eurostat(p)
        with self.assertRaises(ValueError):
            singapore(p)

    def test_unicef(self):
        from survey_tools.coverage_series import deliveries

        p = self.root / "data.csv"
        header = (
            "REF_AREA,INDICATOR,SEX,AGE,AGE_AT_BIRTH,WEALTH_QUINTILE,RESIDENCE,MOTHER_EDUCATION,"
            "UNIT_MULTIPLIER,UNIT_MEASURE,SUB_SECTOR,TIME_PERIOD,OBS_VALUE,OBS_CONF,OBS_STATUS\n"
        )
        row = "MEX,MNCH_INSTDEL,_T,_T,_T,_T,_T,_T,0,PCNT,DELIVERY,2021,90,F,RP\n"
        p.write_text(header + row + row.replace(",90,", ",91,").replace("_T,", "R,", 1))
        self.assertEqual(deliveries(p)["series"], {("MEX", 2021): 90})
        p.write_text(header + row + row.replace(",90,", ",91,"))
        self.assertEqual(deliveries(p)["conflicts"], [("MEX", 2021)])
        p.write_text(header + row.replace(",90,", ",105,"))
        with self.assertRaises(ValueError):
            deliveries(p)

    def test_icu(self):
        p = self.root / "test.zip"
        header = "country_code_iso3,indicator_id,label_en,period_id,val,public_private,status\n"
        line = "BRA,440,Number of ICU hospital beds,2020,12,Both Public and Private Sector,0\n"
        with zipfile.ZipFile(p, "w") as z:
            z.writestr(
                "data.csv",
                header
                + line
                + line.replace("Both Public and Private Sector", "Private"),
            )
        self.assertEqual(americas(p, lambda: None), {"icu_beds": {("BRA", 2020): 12}})
        with self.assertRaises(InterruptedError):
            americas(p, lambda: exec_cancel())
        with zipfile.ZipFile(p, "w") as z:
            z.writestr("data.csv", header + line + line)
        with self.assertRaises(ValueError):
            americas(p, lambda: None)

    def test_evidence_against_previous_snapshot(self):
        base = Path(__file__).parent / "docs" / "phase4"
        self.assertEqual(sorted(NAMES), COUNTRIES)
        with (base / "coverage195" / "countries.csv").open(encoding="utf-8-sig") as f:
            gaps = {r["iso"] for r in csv.DictReader(f) if not r["hospitals"]}
        with (base / "coverage826" / "matrix.csv").open(encoding="utf-8-sig") as f:
            data = list(csv.DictReader(f))
        cells = {(r["iso3"], r["indicator"]): r for r in data if not r["area"]}
        self.assertEqual(len(cells), 195 * (len(METRICS) + len(EXTRA) + len(MAPPED)))
        found = {iso for iso in COUNTRIES if cells[iso, "hospitals"]["value"]}
        self.assertEqual(found & gaps, {"ARE", "CHN", "IDN", "JOR", "SAU"})
        self.assertEqual(len(found), 68)
        nga = [
            r
            for r in data
            if r["iso3"] == "NGA" and r["indicator"] == "facility_records"
        ]
        self.assertEqual(len({r["area"] for r in nga}), 774)
        self.assertEqual(sum(int(r["value"]) for r in nga), 46146)
        self.assertFalse(cells["NGA", "hospitals"]["value"])
        self.assertTrue(all(not r["observation_year"] for r in nga))
        self.assertTrue(
            all(
                cells[c, "osm_amenity_hospital"]["source_category"]
                == "observed mapped facilities"
                for c in COUNTRIES
            )
        )
        self.assertFalse(cells["PAK", "hospitals"]["value"])
        self.assertEqual(cells["PAK", "public_hospitals"]["value"], "1934")
        self.assertEqual(cells["LBY", "primary_ger_pct"]["observation_year"], "2006")
        self.assertTrue(
            all(
                r["missing_reason"] if not r["value"] else len(r["sha256"]) == 64
                for r in data
            )
        )


def exec_cancel():
    raise InterruptedError
