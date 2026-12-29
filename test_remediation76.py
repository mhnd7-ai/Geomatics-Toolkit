"""Offline fault injection for 4C.4-F7.6."""
import json
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from layout_pdfs import export_batch
from survey_tools import geo_store as store
from survey_tools.capmas_catalog import DETAIL, SEARCH, TITLE
from survey_tools.census_refresh import discover
from survey_tools.geo_catalog import GB, specialized, worldpop_years
from survey_tools.geo_credits import manifest, STALE
from survey_tools.recovery import acquire
from survey_tools.repeat_survey import compare_points
from survey_tools.survey_records import iter_points, OutOfOrder


def check(*args):
    pass


class Remediation(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_ordered_and_text_identity(self):
        path = self.root / "survey.csv"
        for ids in (["01", "1"], ["01", "002", "1"]):
            path.write_text("point_number,easting,northing,elevation\n" +
                            "".join(f"{i},1,2,0\n" for i in ids))
            for text in (True, False):
                with self.assertRaisesRegex(ValueError, "duplicate"):
                    list(iter_points(path, preserve_text=text))
                with self.assertRaises(OutOfOrder if len(ids)==3 else ValueError):
                    list(iter_points(path, ordered=True, preserve_text=text))
        path.write_text("point_number,easting,northing,elevation\n001,1,2,0\n02,1,3,0")
        self.assertEqual([p.number for p in iter_points(path,preserve_text=True)],["001","02"])
        second = self.root/"numeric.csv"
        second.write_text(path.read_text().replace("001,","1,").replace("02,","2,"))
        self.assertEqual(len(list(compare_points(path,second,0,0,ordered=True))),2)
        second.write_text("point_number,easting,northing,elevation,  \n1,1,2,0,")
        with self.assertRaisesRegex(ValueError,"headers"):
            list(iter_points(second))

    def test_layout_lifetime(self):
        def write(n,path):
            Path(path).write_bytes(b"PDF")
            if not n:
                raise InterruptedError
        with self.assertRaises(InterruptedError):
            export_batch([("x",0)],self.root,write)
        self.assertFalse(list(self.root.iterdir()))
        with self.assertRaises(InterruptedError):
            export_batch([("a",1),("b",0)],self.root,write)
        self.assertEqual([p.name for p in self.root.glob("*/*")],["001-a.pdf"])
        out = export_batch([("ok",1)],self.root,write)
        self.assertEqual((out/"001-ok.pdf").read_bytes(), b"PDF")

    def test_capmas_pages(self):
        scope = ("EGY",1,2017)
        def fetch(url,path,*a,**k):
            n = int(url[-1])
            self.assertEqual(url,SEARCH+str(n))
            row = dict(id=151,name=TITLE,publicationDetail=dict(id=n,year=2015+n))
            path.write_text(json.dumps(dict(data=[row],page=dict(currentPage=n,totalPages=2,totalCount=2))))
        with patch("survey_tools.census_refresh.transfer",fetch):
            target,receipt = discover(scope,{scope:()},self.root,check)
            self.assertEqual((target,receipt["latest"],len(receipt["pages"])),(scope,2017,2))
            self.assertEqual(receipt["detail"],DETAIL+"151")
            self.assertFalse(list(self.root.iterdir()))

    def test_capmas_alternative_and_throttle(self):
        scope = ("EGY",1,2017)
        def fetch(url,path,*a,**k):
            if url.startswith(SEARCH):
                raise store.NetworkError("offline")
            self.assertEqual(url,DETAIL+"151")
            path.write_text(json.dumps(dict(data=dict(id=151,name=TITLE,publicationDetail=dict(year=2017)))))
        with patch("survey_tools.census_refresh.transfer",fetch):
            _,info = discover(scope,{},self.root,check)
            self.assertEqual(info["observed"],2017)
            self.assertIsNone(info["latest"])
        with patch("survey_tools.census_refresh.transfer",side_effect=store.Throttled("backoff",40)) as get:
            self.assertEqual(discover(scope,{},self.root,check)[1]["status"],"throttled")
            self.assertEqual(get.call_count,1)
        with patch("survey_tools.census_refresh.transfer",side_effect=InterruptedError):
            with self.assertRaises(InterruptedError):
                discover(scope,{},self.root,check)

    def test_edition_mismatch_and_isolation(self):
        def fetch(url,path,*a,**k):
            path.write_text('[{"id":"2030"}]' if "ibge" in url else '{"dataset":[{"c_vintage":2020,"c_dataset":["dec","pl"]}]}')
        scope = ("BRA",1,2022)
        us = ("USA",1,2020)
        with patch("survey_tools.census_refresh.transfer",fetch):
            result,info = discover(scope,{},self.root,check)
            self.assertEqual((result,info["observed"],info["latest"]),(scope,2030,None))
            self.assertEqual(discover(us,{us:()},self.root,check)[1]["latest"],2020)

    def test_stale_consent_limit_and_provenance(self):
        def seed(url,path,*a,**k):
            path.write_bytes(b"[1]")
            return dict(bytes=3)
        with patch.object(store,"transfer",seed),store.Cache(self.root).fetch(GB,"json",check) as (p,r):
            meta = p.with_suffix(".json")
        with patch.object(store,"wait"), patch.object(store,"transfer",side_effect=store.NetworkError("offline")):
            for days,consent,allowed in [(31,0,False),(31,2,True),(33,2,False)]:
                meta.write_text(json.dumps(dict(r,created=time.time()-days*86400)))
                for offline in (True,False):
                    cache = store.Cache(self.root,offline=offline,max_stale_days=consent)
                    if not allowed:
                        with self.assertRaises(store.GeoError),cache.fetch(GB,"json",check):
                            self.fail()
                    else:
                        with cache.fetch(GB,"json",check) as (_,receipt):
                            report = manifest([dict(name="geoBoundaries",catalog=receipt)])
                            self.assertIn(STALE,report["warnings"])
                            self.assertIn(STALE,manifest([report])["warnings"])

    def test_lock_and_recovery_probe(self):
        cache=store.Cache(self.root)
        with acquire(self.root),patch.object(store,"wait",side_effect=AssertionError("GUI wait")):
            with self.assertRaisesRegex(store.GeoError,"busy"):
                cache.manage(check)
        circuit = self.root/"www.geoboundaries.org.circuit"
        circuit.write_text(json.dumps(dict(count=3,time=time.time())))
        with patch.object(store,"transfer") as fetch:
            with self.assertRaisesRegex(store.NetworkError,"circuit"),cache.fetch(GB,"json",check):
                self.fail()
            fetch.assert_not_called()
            circuit.write_text(json.dumps(dict(count=3,time=time.time()-16)))
            def valid(url,path,*a,**k):
                path.write_bytes(b"[1]")
                return dict(bytes=3)
            fetch.side_effect=valid
            with cache.fetch(GB,"json",check):
                self.assertFalse(circuit.exists())
            self.assertEqual(fetch.call_count,1)

    def test_worldpop_catalogue_and_offline(self):
        def report(url,path,*args,**kwargs):
            rows = [dict(public="Y",iso3=iso,popyear=str(year),project="Population Counts",
                         files=[specialized("worldpop",dict(iso=iso,year=year))[0]])
                    for iso,year in [("BRA",2019),("BRA",2016),("MEX",2015)]]
            rows.append(dict(rows[0],popyear="2020",files=["https://example.invalid/untrusted.tif"]))
            path.write_text(json.dumps(dict(data=rows)))
            return dict(bytes=path.stat().st_size)
        with patch.object(store,"transfer",report):
            result = worldpop_years(store.Cache(self.root),"BRA",check,check)
            self.assertEqual(result["years"],[2016,2019])
        with patch.object(store,"transfer",side_effect=AssertionError("network")):
            result = worldpop_years(store.Cache(self.root,offline=True),"BRA",check,check)
            self.assertEqual(result["receipt"]["cache"],"hit")

    def test_throttled_archive_requires_verified_bytes(self):
        from survey_tools.census_recovery import verified
        import hashlib
        digest = hashlib.sha256(b"archive").hexdigest()
        output = self.root/"out"
        with patch("survey_tools.census_recovery.transfer",side_effect=AssertionError("network")):
            with self.assertRaises(store.GeoError):
                verified(GB,output,digest,check,100,self.root,cache_only=True)
            (self.root/digest).write_bytes(b"archive")
            report = verified(GB,output,digest,check,100,self.root,cache_only=True)
            self.assertEqual(report["mode"],"verified-cache")
            self.assertEqual(output.read_bytes(),b"archive")

    def test_package_survives_write_failure(self):
        from scripts.build_plugin import build
        original = build(self.root)
        before = original.read_bytes()
        with patch("scripts.build_plugin.ZipFile.writestr",side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                build(self.root)
        self.assertEqual(list(self.root.iterdir()),[original])
        self.assertEqual(original.read_bytes(),before)
