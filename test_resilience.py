import time
import errno
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from survey_tools import geo_store as store
from survey_tools.geo_catalog import catalog, GB
from survey_tools.publication import new_text
from survey_tools.resilience import retry_file, summary


def check():
    pass


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.cache = store.Cache(self.root, max_stale_days=2)
        pause = patch.object(store,"wait")
        pause.start()
        self.addCleanup(pause.stop)

    def seed(self):
        def fake(url,path,*a,**k):
            path.write_bytes(b'[1]')
            return dict(bytes=3)
        with patch.object(store,"transfer",fake):
            with self.cache.fetch(GB,"json",check,version="v1") as (path,receipt):
                meta = path.with_suffix(".json")
                meta.write_text(json.dumps(dict(receipt,created=time.time()-31*86400)))
        return path

    def test_stale_guards(self):
        path = self.seed()
        with patch.object(store,"transfer",side_effect=store.NetworkError("offline")):
            with self.cache.fetch(GB,"json",check,version="v1") as (_,receipt):
                self.assertEqual(receipt["cache"],"verified_fallback")
            for version,refresh in (("v2",False),("v1",True)):
                self.cache.refresh = refresh
                with self.assertRaises(store.NetworkError), self.cache.fetch(GB,"json",check,version=version):
                    self.fail("wrong vintage or forced refresh")
            self.cache.refresh = False
            path.write_bytes(b'[2]')
            with self.assertRaises(store.NetworkError), self.cache.fetch(GB,"json",check,version="v1"):
                self.fail("corrupt backup")

    def test_reconcile_and_circuit(self):
        circuit = self.root/"www.geoboundaries.org.circuit"
        circuit.write_text("{")
        path = self.seed()
        self.assertFalse(circuit.exists())
        meta = path.with_suffix(".json")
        pending = path.with_suffix(".pending")
        pending.write_text(json.dumps(dict(json.loads(meta.read_text()),sha256="0"*64)))
        self.cache.manage(check)
        self.assertTrue(meta.exists())
        self.assertFalse(pending.exists())
        meta.rename(pending)
        self.assertFalse(self.cache.manage(check)[0].get("corrupt"))
        self.assertTrue(meta.exists())

    def test_interrupted_commit(self):
        def fake(url,path,*a,**k):
            path.write_bytes(b'[2]')
            return dict(bytes=3)
        def interrupt(source,target,*args):
            if Path(source).suffix==".pending":
                raise OSError(errno.ENOSPC,"full")
            os.replace(source,target)
        path = self.seed()
        with patch.object(store,"transfer",fake),patch.object(store,"replace",interrupt):
            with self.assertRaises(OSError),self.cache.fetch(GB,"json",check,version="v1"):
                self.fail()
        self.cache.offline = True
        with self.cache.fetch(GB,"json",check,version="v1") as (p,info):
            self.assertEqual(p,path)
            self.assertEqual(p.read_bytes(),b'[2]')
            self.assertEqual(info["sha256"],store.filehash(path,check))

    def test_schema_rejection_before_commit(self):
        row = dict(boundaryISO="EGY",boundaryName="Egypt",boundaryID="1",boundaryType="ADM1",
                   gjDownloadURL=GB+"test",boundaryLicense="test",boundarySource="fixture")
        def publish(url,path,*args,**kwargs):
            path.write_text(json.dumps([row]))
            return dict(bytes=path.stat().st_size)
        with patch.object(store,"transfer",publish):
            _,info = catalog(self.cache,check,check)
            meta = self.root/(info["key"]+".json")
            meta.write_text(json.dumps(dict(info,created=time.time()-31*86400)))
            row["boundary_iso"]="BRA"
            rows,report = catalog(self.cache,check,check)
            self.assertEqual(report["cache"],"verified_fallback")
            self.assertNotIn("boundary_iso",rows[0])
            self.assertEqual(rows[0]["boundaryISO"],"EGY")

    def test_busy_then_success_and_cancellation(self):
        calls = []
        def busy():
            calls.append(1)
            if len(calls)<3:
                raise OSError(errno.EBUSY,"busy")
            return 42
        with patch("survey_tools.resilience.time.sleep"):
            self.assertEqual(retry_file(busy),42)
            calls.clear()
            def cancel():
                raise RuntimeError("cancelled")
            with self.assertRaises(RuntimeError):
                retry_file(busy,check=cancel)
            self.assertEqual(len(calls),1)

    def test_write_failure_no_clobber(self):
        path = self.root/"private-identifier.csv"
        with self.assertRaises(ValueError),new_text(path) as stream:
            stream.write("partial")
            raise ValueError("late parse")
        self.assertFalse(path.exists())
        with self.assertRaises(FileExistsError),new_text(path) as stream:
            stream.write("new")
            path.write_text("original")
        self.assertEqual(path.read_text(),"original")
        self.assertNotIn(path.name,json.dumps(summary()))
