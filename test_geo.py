"""Offline contracts. Live observations are separate from these fixtures."""

from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch, Mock
from urllib.error import HTTPError, URLError
from zipfile import ZipFile
import json
from survey_tools import geo_catalog as c
from survey_tools import geo_store as s


def check():
    pass


class AtlasTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.p = self.root / "data"

    def test_geography(self):
        for country, x, y, epsg in [
            ("EGY Alexandria", 29.8, 31, 32635),
            ("SAU", 46, 24, 32638),
            ("ARE", 55, 25, 32640),
            ("ITA", 12.4, 41, 32633),
            ("DEU", 13, 52, 32633),
            ("USA", -77, 38, 32618),
            ("BRA", -47, -16, 32723),
            ("JPN", 139, 35, 32654),
            ("AUS", 151, -34, 32756),
            ("ZAF", 28, -26, 32735),
            ("IDN", 106, -6, 32748),
        ]:
            with self.subTest(country=country):
                self.assertEqual(
                    c.recommend([x, y, x + 0.05, y + 0.05]), f"EPSG:{epsg}"
                )
        for box in [[179, -18, -179, -17], [24, 22, 36, 31], [-2, -1, 0, 1]]:
            self.assertEqual(c.recommend(box), "geodesic")
        self.assertEqual(c.recommend([8, 85, 9, 86]), "EPSG:32661")
        self.assertEqual(c.recommend([8, -85, 9, -83]), "EPSG:32761")
        self.assertEqual(c.recommend([13, 78, 14, 79]), "EPSG:32633")
        self.assertEqual(c.recommend([8, 60, 9, 61], "area"), "EPSG:6933")
        for b in [[], [180, 1, -180, 2], [3, 4, 3, 5], [0, 0, float("nan"), 1]]:
            with self.assertRaises(s.GeoError):
                c.bounds(b)

    def test_query(self):
        self.assertEqual(len(c.TAGS), 16)
        opts = dict(bbox=[179.95, -18, -179.95, -17.98], categories=list(c.TAGS))
        self.assertEqual(len(list(c.queries(opts))), 2)
        for o in [
            dict(opts, bbox=[1, 1, 3, 4]),
            dict(opts, tags={"amenity": "x];out;"}),
            dict(opts, categories=["?"]),
        ]:
            with self.assertRaises(s.GeoError):
                list(c.queries(o))
        for o in [
            dict(cache=dict(root="here")),
            dict(repair=1),
            dict(expanded_mb=4097),
            dict(provider=""),
            dict(url="file:///"),
            dict(level=True),
        ]:
            with self.assertRaises(s.GeoError):
                c.validate(o)
        for k in ("dem", "cover", "worldpop", "hydro"):
            url, _ = c.specialized(
                k, dict(lat=30, lon=27, iso="EGY", region="af", accepted_license=True)
            )
            self.assertTrue(s.safe_url(url))
        for url in [
            "http://download.geofabrik.de",
            "https://user@data.humdata.org",
            "https://localhost",
            "https://data.humdata.org.other/",
        ]:
            with self.assertRaises(s.GeoError):
                s.safe_url(url)

    def test_discovery(self):
        rows = [
            dict(
                boundaryISO="EGY",
                boundaryType="ADM1",
                boundaryName="Egypt",
                boundaryID="e1",
            )
        ]
        self.assertEqual(set(c.discover(rows, "egy")["EGY"]["levels"]), {"ADM1"})
        self.assertFalse(c.discover(rows, iso="JPN"))

    def test_archive(self):
        folder = self.root / "empty"
        folder.mkdir()
        for bad in [
            "../a.csv",
            "a/../x",
            "/a",
            "x\\a",
            "x\x00a",
            "CON.csv",
            "a:stream",
            "a./b",
        ]:
            with ZipFile(self.p, "w") as z:
                # Windows normalizes backslashes while writing. Put the same
                # raw adversarial name in both headers on every platform.
                z.writestr("X" * len(bad), "test")
            self.p.write_bytes(
                self.p.read_bytes().replace(b"X" * len(bad), bad.encode("ascii"))
            )
            with ZipFile(self.p) as z:
                self.assertEqual(z.infolist()[0].orig_filename, bad)
            with self.assertRaises(s.GeoError):
                s.extract(self.p, folder, check)
        with ZipFile(self.p, "w") as z:
            z.writestr("فرع/ا.csv", "data")
            z.writestr("script.py", "discard")
        with self.assertRaises(s.GeoError):
            s.extract(self.p, folder, check, 2)
        s.extract(self.p, folder, check)
        self.assertEqual((folder / "فرع/ا.csv").read_bytes(), b"data")
        self.assertFalse((folder / "script.py").exists())

    def test_cache(self):
        calls = []

        def fake(url, p, *a, **kw):
            calls.append(url)
            p.write_bytes(b"[1]")
            return dict(bytes=3)

        cache = s.Cache(self.root)
        with patch.object(s, "transfer", fake):
            for state in ("download", "hit"):
                with cache.fetch(c.GB, "json", check) as (p, m):
                    self.assertEqual(m["cache"], state)
                    with self.assertRaises(ValueError):
                        from survey_tools.recovery import acquire

                        with acquire(self.root):
                            pass
            self.assertEqual(len(calls), 1)
        path = p.with_suffix(".json")
        path.write_text(json.dumps(dict(m, created=m["created"]-31*86400)))
        offline = s.Cache(self.root, offline=True, max_stale_days=2)
        with offline.fetch(c.GB, "json", check) as (_, m):
            self.assertTrue(m["stale"])
        p.write_bytes(b"[2]")
        with self.assertRaises(s.GeoError):
            with offline.fetch(c.GB, "json", check):
                pass
        self.assertTrue(cache.manage(check)[0]["corrupt"])
        self.assertFalse(cache.manage(check, m["key"]))
        with self.assertRaises(s.GeoError):
            cache.remove("../x")

    def test_incomplete(self):
        for kind, raw in [
            ("geojson", b"<html>"),
            ("zip", b"broken"),
            ("osm", b"<osm><remark>timeout</remark></osm>"),
            ("json", b"{}"),
            ("pbf", b"bad"),
            ("tif", b"html"),
        ]:
            self.p.write_bytes(raw)
            with self.assertRaises(s.GeoError):
                s.validate_file(self.p, kind)
        with patch.object(s, "transfer", side_effect=OSError(28, "full")):
            with self.assertRaises(OSError):
                with s.Cache(self.root).fetch(c.GB, "json", check):
                    pass
        self.assertFalse(list(self.root.glob("stage-*")))

    @patch.object(s, "wait")
    def test_transfer(self, wait):
        opener = Mock()

        def part(data, status=200, length=4):
            f = BytesIO(data)
            f.status = status
            f.headers = {
                "Content-Type": "application/json",
                "Content-Length": str(length),
                "ETag": '"1"',
                "Content-Range": "bytes 2-3/4",
            }
            return f

        def get(limit=10, stop=check):
            return s.transfer(
                c.GB, self.p, stop, lambda n, total: None, limit=limit, opener=opener
            )

        opener.open.side_effect = [part(b"ab"), part(b"cd", 206, 2)]
        self.assertEqual(get()["bytes"], 4)
        self.assertEqual(self.p.read_bytes(), b"abcd")
        self.assertEqual(opener.open.call_args.args[0].get_header("Range"), "bytes=2-")
        for code in (400, 401, 403, 404, 429, 500):
            opener.open.side_effect = HTTPError(
                c.GB, code, "error", {"Retry-After": "62"}, None
            )
            with self.assertRaisesRegex(s.GeoError, str(code)):
                get()
        opener.open.side_effect = [URLError("dns"), part(b"1234")]
        self.assertEqual(get()["bytes"], 4)
        opener.open.side_effect = [part(b"1234")]
        with self.assertRaises(s.GeoError):
            get(3)
        with self.assertRaises(InterruptedError):
            get(stop=Mock(side_effect=InterruptedError))
