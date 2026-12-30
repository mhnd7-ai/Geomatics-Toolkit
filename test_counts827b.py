import csv
import json
import tempfile
import unittest
from pathlib import Path

from survey_tools import facility_counts as counts
from survey_tools import psa_facilities as psa
from survey_tools.coverage_refresh import commit, ledger, selected, update


class FacilityCounts(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.p = self.root / "data.csv"

    def test_pin_collisions_are_not_institutions(self):
        text = "school_name,latitude,longitude,education_level,connectivity\n"
        text += "Alpha,1,2,Primary,No\nALPHA,1.0,2,Secondary,Yes\nBeta,1,2,Primary,Unknown\n"
        self.p.write_text(text)
        self.assertEqual(
            list(counts.schools(self.p, lambda: None)[0][1].values()), [3, 2, 1]
        )
        with self.assertRaises(InterruptedError):
            counts.schools(self.p, cancel)
        for bad in ("nan", "91", "inf"):
            self.p.write_text(text.replace("Alpha,1", "Alpha," + bad))
            with self.assertRaises(ValueError):
                counts.schools(self.p, lambda: None)

    def test_hospital_status_and_duplicate_ids(self):
        text = (
            "Id,Type,Status,admin1Pcod\n1,Hospital,Approved,ET01\n"
            "2,Hospital,Pending,ET02\n3,Hospital,Denied,ET01\n"
        )
        self.p.write_text(text)
        total = counts.health(self.p, lambda: None)[0][1]
        self.assertEqual(
            total, {"approved_hospital_records": 1, "pending_hospital_records": 1}
        )
        self.p.write_text(text + "1,Hospital,Approved,ET02\n")
        with self.assertRaises(ValueError):
            counts.health(self.p, lambda: None)

    def test_psa_reconciliation(self):
        meta = ("Hospitals", ["Region", "Hospitals", "Year"], ["", "A", "B"], [2024])
        obj = {
            "columns": [{"code": k} for k in meta[1] + [meta[0]]],
            "data": [
                {"key": [str(i), str(j), "0"], "values": [str(v)]}
                for i, row in enumerate(((5, 2, 3), (2, 1, 1), (3, 1, 2)))
                for j, v in enumerate(row)
            ],
        }
        self.p.write_text(json.dumps(obj))
        self.assertEqual(psa.values(self.p, meta, False)[0], ("", 2024, "hospitals", 5))
        for values in ([6, 3, 3], [4, 2, 3]):
            for j, n in enumerate(values):
                obj["data"][j]["values"] = [str(n)]
            self.p.write_text(json.dumps(obj))
            with self.assertRaises(ValueError):
                psa.values(self.p, meta, False)
        obj["data"].pop()
        self.p.write_text(json.dumps(obj))
        with self.assertRaises(ValueError):
            psa.values(self.p, meta, False)

    def test_routing_and_missing_inventory(self):
        self.assertTrue(selected("PSA schools", "PHL", "facility_counts"))
        self.assertFalse(selected("PSA schools", "PHL", "hospitals"))
        self.assertFalse(selected("PSA hospitals", "EGY", "hospitals"))
        self.assertFalse(selected("PSA hospitals", "PHL", "ordinary_schools"))
        result = update(
            self.root,
            self.root / "empty",
            lambda: None,
            "ETH",
            "approved_hospital_records",
            offline=True,
        )
        self.assertEqual(result["changed"], 0)
        self.assertEqual(len(result["failures"]), 1)

    def test_inventory_revision_guard(self):
        row = {
            "iso3": "ETH",
            "area": "",
            "administrative_level": "national",
            "indicator": "approved_hospital_records",
            "observation_year": None,
            "revision_date": "2024-01-01",
            "unit": "count",
            "value": 50,
            "publisher": "Test",
            "retrieval_date": "2025-02-01",
            "source_category": "facility inventory",
            "validation_status": "records only",
            "source_url": counts.FILES["ETH"],
            "sha256": "a" * 64,
        }
        with ledger(self.root / "ledger.sqlite") as db:
            self.assertEqual(commit(db, [row], lambda: None)["changed"], 1)
            for rev, n in [("2023-12-01", 51), ("2024-01-01", 52), ("2025-01-01", 99)]:
                candidate = dict(row, revision_date=rev, value=n, sha256="b" * 64)
                self.assertEqual(commit(db, [candidate], lambda: None)["review"], 1)
            self.assertEqual(
                json.loads(db.execute("SELECT payload FROM current").fetchone()[0]), row
            )
            candidate = dict(row, revision_date="2025-01-01", value=51, sha256="c" * 64)
            self.assertEqual(commit(db, [candidate], lambda: None)["changed"], 1)

    def test_snapshot(self):
        base = Path(__file__).parent / "docs/phase4/counts827b"
        sources = json.loads((base / "sources.json").read_text(encoding="utf8"))
        pairs = {(r["url"], r["sha256"]) for r in sources.values()}
        with (base / "facility_counts.csv").open(encoding="utf-8-sig") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(
            len({(r["iso3"], r["area"], r["indicator"]) for r in rows}), 650
        )
        self.assertTrue(all((r["source_url"], r["sha256"]) in pairs for r in rows))
        self.assertTrue(
            all(
                not r["observation_year"] and r["indicator"] != "hospitals"
                for r in rows
                if r["source_category"] == "facility inventory"
            )
        )


def cancel():
    raise InterruptedError
