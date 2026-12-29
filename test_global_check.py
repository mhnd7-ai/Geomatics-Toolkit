import gzip
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from survey_tools.global_check import hospitals, reconcile, verify, WPP
from survey_tools.geo_store import Cache


class Verification(unittest.TestCase):
    def test_comparability(self):
        with TemporaryDirectory() as d:
            p = Path(d)/"data.csv"
            p.write_text("iso,year,unit,count,source,family,license\n"
                         "EGY,2020,hospitals,0,a,A,test\nEGY,2020,hospitals,4,b,B,test\n"
                         "EGY,2021,hospitals,2,c,C,test\n")
            report = reconcile(p,"EGY",{},lambda:None)
            self.assertEqual([r["difference"] for r in report["comparisons"]],[4])
            with p.open("a") as stream:
                stream.write("EGY,2020,hospitals,3,d,B,test\n")
            with self.assertRaises(ValueError):
                reconcile(p,"EGY",{},lambda:None)

    def test_fallback(self):
        from contextlib import contextmanager
        from survey_tools.geo_store import GeoError
        with TemporaryDirectory() as d:
            path = Path(d)/"test.gz"
            path.write_bytes(gzip.compress(b"ISO3_code,Variant,Time,PopTotal\nEGY,Medium,2024,1.501\n"
                                           b"EGY,Medium,2100,2\n"))

            class Fixture:
                @contextmanager
                def fetch(self,url,kind,check,validate):
                    if url != WPP:
                        raise GeoError("offline")
                    validate(path)
                    yield path, {}

            r = verify(Fixture(),"EGY",lambda:None,2025)
            self.assertEqual(r["population_source"],"UN_WPP2024")
            self.assertEqual(r["latest"]["UN_WPP2024"]["value"],1501)
            self.assertTrue(r["latest"]["UN_WPP2024"]["projection"])
            self.assertEqual(len(r["failures"]),4)
            self.assertIsNone(r["population_comparison"])
            self.assertFalse(verify(Cache(root=d,offline=True),"ITA",lambda:None)["latest"])

    def test_bad_dimension(self):
        with TemporaryDirectory() as d:
            p = Path(d)/"bad.csv"
            p.write_text("REF_AREA,MEASURE,UNIT_MEASURE\nCAN,H,BEDS\n")
            with self.assertRaises(ValueError):
                hospitals(p,"CAN")

    def test_office_identity(self):
        from survey_tools.global_check import OFFICES
        self.assertIn("indec.gob.ar",OFFICES["ARG"])
        self.assertIn("cbs.aw",OFFICES["ABW"])

    def test_january(self):
        import json
        from survey_tools.global_check import january
        with TemporaryDirectory() as d:
            p = Path(d)/"euro.json"
            dims = dict(freq="A",unit="NR",age="TOTAL",sex="T",geo="IT",time="2024")
            p.write_text(json.dumps(dict(source="ESTAT",id=list(dims),size=[1]*6,value={"0":0},
                dimension={k:dict(category=dict(index={v:0})) for k,v in dims.items()})))
            self.assertEqual(january(p,"IT"),{2024:0})
            with self.assertRaises(ValueError):
                january(p,"IE")
