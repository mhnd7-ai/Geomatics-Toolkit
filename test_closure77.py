"""Census contracts and partial publication on local disposable data."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch
from urllib.error import HTTPError

from layout_pdfs import export_batch
from survey_tools import census_refresh as refresh, geo_store as store
from survey_tools.census_recovery import verified
from survey_tools.publisher_routes import alternatives, BR_SERIES

PIN = "3bffd8eef8d0ca97edf33d3d46b55a672a019ec9a3b287ec73ad6da61d037a0a"
BRA = ("BRA", 1, 2022)


def check():
    pass


class Closure(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_typed_discovery(self):
        for code, status in [(403, "permanent"), (404, "permanent"), (429, "throttled"),
                             (503, "temporary"), (504, "temporary")]:
            opener = Mock()
            opener.open.side_effect = HTTPError(refresh.CATALOGS["BRA"], code, "", {}, None)
            with patch.object(store, "build_opener", return_value=opener), patch.object(store, "wait"):
                result, info = refresh.discover(BRA, {}, self.root, check)
            self.assertEqual(result, BRA)
            self.assertIsNone(info["latest"])
            self.assertEqual((info["status"], info["http"]), (status, code))
            self.assertEqual(opener.open.call_count, 3 if status == "temporary" else 1)
            if code == 429:
                self.assertGreaterEqual(info["retry_after"], 60)

    def test_no_truncated_vintage(self):
        with patch.object(refresh, "transfer", lambda url,p,*a,**kw: p.write_bytes(b'[{"id":2022.8}]')):
            scope, info = refresh.discover(BRA, {BRA: None}, self.root, check)
        self.assertEqual(scope, BRA)
        self.assertIsNone(info["latest"])

    def test_fixed_ibge(self):
        url = BR_SERIES + "2022"
        routes = alternatives(url, PIN, self.root, None, check)
        self.assertEqual(len(routes), 2)
        self.assertTrue(all(r.startswith(url + "/") for r in routes))
        def changed(route, p, *args, **kwargs):
            p.write_bytes(b"other edition")
        out = self.root/"out"
        with patch("survey_tools.census_recovery.transfer", side_effect=changed) as fetch:
            with self.assertRaises(store.GeoError):
                verified(url, out, PIN, check, 100, self.root)
            self.assertEqual([call.args[0] for call in fetch.call_args_list], [url, *routes])
        self.assertFalse(out.exists())

    def test_second_route_verification(self):
        digest = sha256(b"historical").hexdigest()
        def fetch(route, path, *args, **kwargs):
            path.write_bytes(b"historical" if route == "second" else b"changed")
        with patch("survey_tools.census_recovery.transfer", fetch), patch(
                "survey_tools.census_recovery.alternatives", return_value=["first", "second"]):
            result = verified("primary", self.root/"out", digest, check, 100, self.root)
        self.assertEqual(result["selected"], "second")

    def test_layout_interruption(self):
        for failure in (OSError, InterruptedError):
            for previous in (False, True):
                with self.subTest(failure=failure, previous=previous), TemporaryDirectory() as tmp:
                    def write(success, file):
                        path = Path(file)
                        path.with_suffix(".tmp").write_bytes(b"sidecar")
                        path.write_bytes(b"complete" if success else b"incomplete")
                        if not success:
                            raise failure("stop")
                    layouts = ([("A",True)] if previous else []) + [("B",False)]
                    with self.assertRaises(InterruptedError if failure is InterruptedError else RuntimeError):
                        export_batch(layouts, tmp, write)
                    files = list(Path(tmp).rglob("*"))
                    self.assertEqual(len(files), 2 if previous else 0)
                    if previous:
                        self.assertEqual(next(Path(tmp).rglob("*.pdf")).read_bytes(), b"complete")
