import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.error import HTTPError

from survey_tools import geo_store as store
from survey_tools.coverage_refresh import commit, freshness, ledger, selected, update
from survey_tools.coverage_series import release_links
from survey_tools.hospital_updates import BAHRAIN, sectors
from survey_tools.recovery import acquire


def check():
    pass


def valid(p):
    if not json.loads(p.read_bytes()):
        raise store.GeoError("empty")


def transfer(url, path, *a, **kw):
    path.write_bytes(b"[1]")
    return {"bytes": 3, "etag": '"abc"', "modified": "Tue, 01 Dec 2026 00:00:00 GMT"}


def record():
    return {
        "iso3": "BHR",
        "indicator": "hospitals",
        "area": "",
        "administrative_level": "national",
        "unit": "count",
        "source_category": "official national statistics",
        "validation_status": "source validated",
        "publisher": "Bahrain NHRA",
        "retrieval_date": "2026-12-29",
        "sha256": "0" * 64,
        "source_url": BAHRAIN,
        "observation_year": 2024,
        "value": 34,
    }


class RefreshTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)
        self.cache = store.Cache(self.root / "cache")
        with (
            patch.object(store, "transfer", transfer),
            self.cache.fetch(BAHRAIN, "json", check, validate=valid) as (path, info),
        ):
            self.blob = path
            self.receipt = info

    def test_cross_process_reader_during_writer(self):
        code = """from survey_tools.geo_store import Cache
from pathlib import Path
import sys
with Cache(Path(sys.argv[1]), offline=True).read_series(sys.argv[2],'json',lambda:None,validate=lambda p:None) as (p, meta):
 assert p.read_bytes()==b'[1]' and meta['cache']=='hit'
"""
        with acquire(self.cache.root):
            proc = subprocess.run(
                [sys.executable, "-c", code, str(self.cache.root), BAHRAIN],
                timeout=20,
                check=False,
            )
            self.assertEqual(proc.returncode, 0)

    def test_route_policy_precedes_warm_snapshot(self):
        class Restricted(store.Cache):
            def fetch(self, url, *args, **kwargs):
                if url == BAHRAIN:
                    raise store.NetworkError("Primary unavailable")
                return super().fetch(url, *args, **kwargs)

        cache = Restricted(self.cache.root, offline=True)
        with (
            self.assertRaises(store.NetworkError),
            cache.read_series(BAHRAIN, "json", check, validate=valid),
        ):
            self.fail("A warm primary must not bypass the route policy")

    def test_generation_replacement(self):
        def second(url, p, *a, **kw):
            p.write_bytes(b"[2]")
            return {"bytes": 3}

        with (
            self.cache.read_series(BAHRAIN, "json", check, validate=valid) as (
                snap,
                _,
            ),
            patch.object(store, "transfer", second),
            store.Cache(self.cache.root, refresh=True).fetch(
                BAHRAIN, "json", check, validate=valid
            ),
        ):
            self.assertEqual(self.blob.read_bytes(), b"[2]")
            self.assertEqual(snap.read_bytes(), b"[1]")
        self.assertFalse(snap.exists())

    def test_corruption_and_failed_update(self):
        def broken(url, p, *a, **kw):
            p.write_bytes(b"[]")
            return {"bytes": 2}

        with (
            self.assertRaises(store.GeoError),
            patch.object(store, "transfer", broken),
            store.Cache(self.cache.root, refresh=True).fetch(
                BAHRAIN, "json", check, validate=valid
            ),
        ):
            self.fail()
        self.assertEqual(self.blob.read_bytes(), b"[1]")
        self.blob.write_bytes(b"[9]")
        with (
            self.assertRaises(store.CacheMiss),
            store.Cache(self.cache.root, offline=True).read_series(
                BAHRAIN, "json", check, validate=valid
            ),
        ):
            self.fail()

    def test_conditional(self):
        opener = Mock()
        opener.open.side_effect = HTTPError(BAHRAIN, 304, "unchanged", {}, None)
        with (
            patch.object(store, "build_opener", return_value=opener),
            store.Cache(self.cache.root, refresh=True).fetch(
                BAHRAIN, "json", check, validate=valid
            ) as (path, info),
        ):
            self.assertEqual(info["retrieved"], self.receipt["retrieved"])
            self.assertEqual(info["cache"], "revalidated")
            self.assertEqual(path.read_bytes(), b"[1]")
        headers = opener.open.call_args.args[0].headers
        self.assertEqual(headers["If-none-match"], '"abc"')
        self.assertEqual(headers["If-modified-since"], self.receipt["modified"])

    def test_quarantine(self):
        with ledger(self.root / "ledger") as db:
            r = record()
            commit(db, [r], check)
            for diff in (
                {"unit": "per 1000"},
                {"value": 35},
                {"observation_year": 2023},
                {"observation_year": 2025, "value": 1234},
                {"source_category": "international estimate"},
                {"source_url": "http://example.org"},
                {"value": -1},
                {"observation_year": 3000},
            ):
                self.assertEqual(commit(db, [dict(r, **diff)], check)["review"], 1)
            self.assertEqual(
                json.loads(db.execute("select payload from current").fetchone()[0]), r
            )
            new = dict(r, value=36, observation_year=2025)
            with self.assertRaises(ValueError):
                commit(db, [new, new], check)
            self.assertEqual(
                db.execute("select count(*) from revisions").fetchone()[0], 8
            )
            self.assertEqual(commit(db, [new], check)["changed"], 1)
            self.assertEqual(
                db.execute("select count(*) from revisions").fetchone()[0], 9
            )

    def test_termination(self):
        path = self.root / "ledger"
        with ledger(path) as db:
            commit(db, [record()], check)
        code = """import os,sys,sqlite3
db=sqlite3.connect(sys.argv[1])
db.execute('delete from current')
os._exit(23)
"""
        self.assertEqual(
            subprocess.run(
                [sys.executable, "-c", code, str(path)], timeout=20, check=False
            ).returncode,
            23,
        )
        with ledger(path) as db:
            self.assertEqual(
                db.execute("select count(*) from current").fetchone()[0], 1
            )

    def test_scoped_offline(self):
        self.assertTrue(selected("Kemenkes", "IDN", "hospitals"))
        self.assertFalse(selected("Kemenkes", "EGY", "hospitals"))
        self.assertFalse(selected("OECD", "IDN", "doctors"))
        with patch.object(store, "transfer", side_effect=AssertionError("network")):
            result = update(
                self.root, self.cache.root, check, "EGY", "hospitals", offline=True
            )
        self.assertEqual(result["changed"], 28)
        self.assertTrue(result["failures"])
        self.assertEqual(freshness(None), "undated")
        self.assertEqual(freshness(2003), "historical")

    def test_catalog(self):
        p = self.root / "test"
        p.write_text('<a href="https://invalid.org/files/2026.zip">')
        with self.assertRaises(ValueError):
            release_links(p)
        p.write_text(
            json.dumps(
                {
                    "total_count": 1,
                    "results": [
                        {"year": "2024", "sector": "Private Hospitals", "value": 11}
                    ],
                }
            )
        )
        with self.assertRaises(KeyError):
            sectors(p, "BHR")
        p.write_text(
            json.dumps(
                {
                    "total_count": 2,
                    "results": [
                        {"year": "2024", "sector": "Private Hospitals", "value": 11}
                    ],
                }
            )
        )
        with self.assertRaises(ValueError):
            sectors(p, "BHR")
