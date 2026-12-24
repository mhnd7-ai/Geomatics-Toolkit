"""Deterministic failure injection and labelled, synthetic entity tests."""

from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch
from urllib.error import HTTPError, URLError
from survey_tools import geo_catalog as c, geo_store as s
from survey_tools.geo_entities import score, normalize, choose
from survey_tools.geo_credits import manifest
from survey_tools.geo_budget import identities, budget
from survey_tools.geo_resume import cleanup


def check():
    pass


def response(data=b"abcd", etag='"x"', date="Mon", start=None):
    obj = BytesIO(data)
    obj.status = 200 if start is None else 206
    obj.headers = {
        "Content-Length": str(4 if start is None else 4 - start),
        "Content-Type": "application/json",
        "ETag": etag,
        "Last-Modified": date,
    }
    if start is not None:
        obj.headers["Content-Range"] = f"bytes {start}-3/4"
    return obj


class Transfers(TestCase):
    def setUp(self):
        d = TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)
        self.p = self.root / ("a" * 64 + ".part")
        self.opener = Mock()

    def get(self, *items, retries=0, progress=lambda *a: None):
        self.opener.open.side_effect = list(items)
        with patch.object(s, "wait"):
            return s.transfer(
                c.NE,
                self.p,
                check,
                progress,
                opener=self.opener,
                limit=32,
                retries=retries,
            )

    def interrupt(self):
        with self.assertRaisesRegex(s.NetworkError, "interrupted"):
            self.get(response(b"ab"))
        self.assertEqual(self.p.read_bytes(), b"ab")
        self.assertNotIn("http", self.p.with_suffix(".resume").read_text())

    def test_restart(self):
        self.interrupt()
        self.p.write_bytes(b"abextra")
        self.assertEqual(self.get(response(b"cd", start=2))["resumed_from"], 2)
        self.assertEqual(self.p.read_bytes(), b"abcd")
        self.assertFalse(self.p.with_suffix(".resume").exists())

    def test_killed_writer(self):
        script = """from test_global import *
p=Path(sys.argv[1])
o=Mock()
o.open.return_value=response(b'ab')
s.transfer(c.NE,p,check,lambda *x:os._exit(23),limit=32,opener=o)
"""
        self.assertEqual(
            subprocess.run(
                [sys.executable, "-c", script, str(self.p)], timeout=20
            ).returncode,
            23,
        )
        self.assertEqual(self.get(response(b"cd", start=2))["resumed_from"], 2)

    def test_cancel(self):
        def stop(*args):
            raise InterruptedError

        with self.assertRaises(InterruptedError):
            self.get(response(b"ab"), progress=stop)
        self.assertEqual(self.get(response(b"cd", start=2))["resumed_from"], 2)

    def test_changed_remote(self):
        for bad in (
            response(b"cd", start=2, etag='"z"'),
            response(b"cd", start=2, date="Tue"),
            response(b"d", start=3),
        ):
            self.interrupt()
            self.assertEqual(
                self.get(bad, response(b"new!"), retries=1)["resumed_from"], 0
            )
            self.assertEqual(self.p.read_bytes(), b"new!")
        self.interrupt()
        self.assertEqual(self.get(response(b"full"))["resumed_from"], 0)

    def test_corrupt_expired(self):
        for field in ("time", "sha256", "key"):
            self.interrupt()
            path = self.p.with_suffix(".resume")
            r = json.loads(path.read_bytes())
            r[field] = 0
            path.write_text(json.dumps(r))
            self.get(response())
            self.assertIsNone(self.opener.open.call_args.args[0].get_header("Range"))
        os.utime(self.p, (1, 1))
        cleanup(self.root)
        self.assertFalse(self.p.exists())
        with patch(
            "survey_tools.geo_resume.shutil.disk_usage", return_value=Mock(free=0)
        ):
            with self.assertRaises(OSError):
                self.get(response())

    def test_errors(self):
        for code in (400, 403, 404, 429, 500, 502, 503, 504):
            with self.assertRaises(s.GeoError):
                self.get(HTTPError(c.NE, code, "", {}, None))
        with self.assertRaises(s.NetworkError):
            self.get(URLError("network"))
        self.assertEqual(
            self.get(HTTPError(c.NE, 503, "", {}, None), response(), retries=1)[
                "attempts"
            ],
            2,
        )

    def test_overpass_gateway(self):
        url = next(c.queries(dict(categories=["schools"], bbox=[1, 1, 1.01, 1.01])))
        self.assertIn("out+body+asc", url)

        def fetch(*items, retries=2):
            self.opener.reset_mock()
            self.opener.open.side_effect = list(items)
            return s.transfer(url, self.p, check, lambda *a: None,
                              limit=1024, retries=retries, opener=self.opener)

        def error(code=502, headers=None):
            return HTTPError(url, code, "", headers or {}, None)

        with patch.object(s, "wait") as pause:
            for code, headers, retries in [(429, {}, 2), (502, {"Retry-After": "60"}, 2), (502, {}, 0)]:
                with self.assertRaises(s.NetworkError):
                    fetch(error(code, headers), retries=retries)
                self.assertEqual(self.opener.open.call_count, 1)
            with self.assertRaises(s.NetworkError):
                fetch(error(), error())
            self.assertEqual(self.opener.open.call_count, 2)
            self.assertEqual(fetch(TimeoutError(), response())["recovery"], "timeout")
            self.p.unlink()
            result = fetch(error(), response())
            self.assertEqual(result["recovery"], "HTTP 502")
            first, second = [call.args[0] for call in self.opener.open.call_args_list]
            self.assertEqual(first.get_method(), "GET")
            self.assertEqual(second.get_method(), "POST")
            self.assertEqual(second.full_url, c.OVER)
            self.assertEqual(second.data.decode(), url.partition("?")[2])
            self.assertGreaterEqual(pause.call_args.args[0], 5)

    def test_breaker(self):
        cache = s.Cache(self.root)
        with (
            patch.object(s, "wait"),
            patch.object(
                s, "transfer", side_effect=s.NetworkError("Network unavailable")
            ) as get,
        ):
            for _ in range(4):
                with self.assertRaises(s.NetworkError):
                    with cache.fetch(c.GB, "json", check):
                        pass
            self.assertEqual(get.call_count, 3)
        with patch.object(
            s, "transfer", side_effect=s.Throttled("Provider HTTP 429", 60)
        ):
            with self.assertRaises(s.Throttled):
                with cache.fetch(c.NE, "zip", check):
                    pass
            with self.assertRaisesRegex(s.GeoError, "cooldown"):
                with cache.fetch(c.NE, "zip", check):
                    pass

    def test_profiles(self):
        for p in ("low", "balanced", "high", "custom"):
            with identities(dict(profile=p, chunk=1)) as seen:
                for i in range(300):
                    self.assertFalse(seen(str(i)))
                self.assertTrue(seen("0"))
        with self.assertRaises(s.GeoError):
            budget(dict(memory_mb=10000000))

    def test_subdivision(self):
        from unittest.mock import patch

        with patch.dict(
            "os.environ", GEOMATICS_OVERPASS="https://approved.example/api/interpreter"
        ):
            u = next(
                c.queries(
                    dict(
                        endpoint="managed",
                        categories=["schools"],
                        bbox=[1, 1, 1.1, 1.1],
                    )
                )
            )
            self.assertEqual(s.safe_url(u), "approved.example")
            with self.assertRaises(s.GeoError):
                s.safe_url("https://approved.example/other")
        o = dict(categories=["schools"], bbox=[1, 1, 1.15, 1.15], max_span=0.1)
        self.assertEqual(len(list(c.queries(o))), 4)
        for v in [dict(endpoint="bad"), dict(max_span=0.01)]:
            with self.assertRaises(s.GeoError):
                list(c.queries(dict(o, **v)))

    def test_products(self):
        self.assertIn(
            "2005/FJI/fji_ppp_2005",
            c.specialized("worldpop", dict(iso="FJI", year=2005))[0],
        )
        with self.assertRaises(s.GeoError):
            c.specialized("worldpop", dict(iso="FJI", year=2024))
        for opt in (
            dict(axis="yx"),
            dict(namespaces=["x"]),
            dict(mapping=[1, 2]),
            dict(resolution=float("nan")),
        ):
            with self.assertRaises(s.GeoError):
                c.validate(opt)
        sources = [
            dict(provider="local", level=2, year=2020),
            dict(provider="hdx", level=2, year=2025, parent_field="parent"),
        ]
        self.assertEqual(choose(sources, 2, ["local", "hdx"])["provider"], "local")
        self.assertEqual(
            choose(sources, 2, ["local", "hdx"], parent=True)["provider"], "hdx"
        )
        with self.assertRaises(s.GeoError):
            choose(sources, 3, ["hdx"])
        r = manifest(
            [dict(name="HDX", license="CC BY"), dict(name="OSM", license="ODbL")] * 2
        )
        self.assertEqual(len(r["sources"]), 2)
        self.assertTrue(r["warnings"])
        self.assertFalse(r["redistribution_cleared"])

    def test_labeled(self):
        a = dict(id="001", namespace="A", name="Al Nur", phone="123", category="school")
        arabic = dict(name="مَدْرَسَة النّور", category="school")
        fixtures = [
            (a, a, 0, False, True),
            (a, dict(a, namespace="B", name="AL nur"), 8, False, True),
            (arabic, dict(name="مدرسة النور", category="school"), None, True, True),
            (
                dict(name="Central Hospital", address="Main"),
                dict(name="Central Hospitl", address="Main"),
                4,
                False,
                True,
            ),
            (a, dict(name="Al Nur", category="clinic"), 2, False, False),
            (a, dict(name="Al Nasr", category="school"), 1, False, False),
            ({}, {}, 1, False, False),
            (a, dict(name="Al Nur"), 5000, False, False),
            (
                dict(name="East", category="school"),
                dict(name="West", category="school"),
                0,
                True,
                False,
            ),
        ]
        self.assertEqual(normalize("إسـكندرية"), "اسكندرية")
        result = [score(x, y, d, g, {})["status"] for x, y, d, g, _ in fixtures]
        self.assertEqual(
            [v not in ("distinct feature", "insufficient information") for v in result],
            [f[-1] for f in fixtures],
        )
        self.assertEqual(len(set(result)), 5)

    def test_recovery_without_ranges(self):
        from survey_tools.geo_resume import atomic

        self.interrupt()
        result = self.get(
            HTTPError(c.NE, 416, "", {}, None), response(b"new!"), retries=1
        )
        self.assertEqual(result["resumed_from"], 0)
        self.assertEqual(self.p.read_bytes(), b"new!")
        record = self.root / "atomic"
        atomic(record, {"v": 2})
        with self.assertRaises(ValueError):
            atomic(record, {"v": float("nan")})
        self.assertEqual(record.read_bytes(), b'{"v": 2}')
        self.assertFalse(list(self.root.glob("state-*")))
        for status, length in [(201, 4), (200, 33), (200, -1)]:
            bad = response()
            bad.status = status
            bad.headers["Content-Length"] = str(length)
            with self.assertRaises(s.GeoError):
                self.get(bad)

    def test_source_contracts(self):
        c.validate(
            dict(types={"temperature": "number"}, chunk=512, year=2009, max_span=0.1)
        )
        for bad in (
            dict(types=[]),
            dict(chunk=True),
            dict(max_span=0),
            dict(required=[2]),
        ):
            with self.assertRaises(s.GeoError):
                c.validate(bad)
        with self.assertRaises(s.GeoError):
            c.recommend([0, 0, 1, 1], "invalid")
        self.assertEqual(c.recommend([4, 57, 5, 58]), "EPSG:32632")
        self.assertEqual(c.recommend([0, 0, 1, 1], "display"), "EPSG:4326")
        for key, opts in [
            ("worldpop", dict(iso="eg")),
            ("cover", dict(lat=1, lon=0)),
            ("dem", dict(lat=111, lon=3)),
            ("hydro", dict(region="../bad", accepted_license=True)),
        ]:
            with self.assertRaises(s.GeoError):
                c.specialized(key, opts)
        sources = [dict(provider="local", year=y, level=2) for y in (2021, 2023)]
        with self.assertRaisesRegex(s.GeoError, "Ambiguous"):
            choose(sources, 2, ["local"])
        self.assertEqual(choose(sources, 2, ["local"], "2021"), sources[0])
        with self.assertRaises(s.GeoError):
            score({}, {}, 1, False, dict(fuzzy=2))
        self.assertEqual(
            score(
                dict(id="a", namespace="key"),
                dict(id="a", namespace="key"),
                5000,
                False,
                {},
            )["status"],
            "potential duplicate",
        )

    def test_cache_contention_and_orphan_cleanup(self):
        cache = s.Cache(self.root)
        with (
            patch("survey_tools.recovery.acquire", side_effect=ValueError),
            patch.object(s, "wait"),
        ):
            with self.assertRaisesRegex(s.GeoError, "busy"):
                cache.manage(check)
        orphan = self.root / ("c" * 64 + ".blob")
        stage = self.root / "stage-abandoned"
        stage.mkdir()
        orphan.write_bytes(b"discard")
        self.assertEqual(cache.manage(check), [])
        self.assertFalse(stage.exists() or orphan.exists())
        with self.assertRaises(s.GeoError):
            cache.inspect("../escape", check)

    def test_redirect_and_tls_policy(self):
        import ssl

        req = s.Request(c.NE)
        r = s.Redirect()
        for url in (
            c.GB,
            "http://naturalearth.s3.amazonaws.com/",
            "https://example.invalid/",
        ):
            with self.assertRaises(s.GeoError):
                r.redirect_request(req, None, 302, "", {}, url)
        self.assertEqual(
            r.redirect_request(req, None, 302, "", {}, c.REGIONS).full_url, c.REGIONS
        )
        handler = s.Transport(13)
        with patch.object(handler, "do_open") as opened:
            handler.https_open(req)
            ctx = opened.call_args.kwargs["context"]
            self.assertEqual(ctx.verify_mode, ssl.CERT_REQUIRED)
            self.assertTrue(ctx.check_hostname)
            connection = opened.call_args.args[0]("example.invalid")
            connection.sock = Mock()
            with patch.object(s.http.client.HTTPSConnection, "connect"):
                connection.connect()
            connection.sock.settimeout.assert_called_once_with(13)
        self.assertEqual(s.delay("bad date"), 0)
        self.assertEqual(s.delay("Wed, 21 Oct 2015 07:28:00 GMT"), 0)
