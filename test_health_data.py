import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from survey_tools.geo_store import Cache, NetworkError, Throttled
from survey_tools.health_data import (BANK, MOH, WHO, TITLES, catalogue, global_health, mapped,
                                      malaysia_beds, metrics, retrieve, series)


class HealthTest(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.path = self.root/"fixture.json"

    def test_balance(self):
        self.assertEqual(metrics(0,10001,1),(0,-2))
        self.assertEqual(metrics(7,20000,2),(3.5,3))
        self.assertEqual(metrics(1,10000,1),(1,0))
        self.assertEqual(metrics(4,0,1),(None,None))
        self.assertEqual(metrics(None,3000,1),(None,None))
        self.assertEqual(metrics(4,20000),(2,None))
        for value in (True,-1,1.2,float("inf")):
            self.assertRaises(ValueError,metrics,value,4000)

    def test_catalogue(self):
        title = TITLES["doctors"]
        rows = [dict(Language="EN",IndicatorName=title,IndicatorCode="NEW_1")]
        self.path.write_text(json.dumps(dict(value=rows)))
        self.assertEqual(catalogue(self.path),{"doctors":"NEW_1"})
        rows.append(dict(rows[0],IndicatorCode="OTHER_2"))
        self.path.write_text(json.dumps(dict(value=rows)))
        self.assertRaises(ValueError,catalogue,self.path)

    def test_year_and_disaggregation(self):
        r = dict(IndicatorCode="A",SpatialDim="EGY",SpatialDimType="COUNTRY",
                 TimeDimType="YEAR",TimeDim=2017,NumericValue=0)
        def parse(rows):
            self.path.write_text(json.dumps(dict(value=rows)))
            return series(self.path,"A",{"EGY"},2017,False,True,lambda:None)
        self.assertEqual(parse([r,dict(r,TimeDim=2021),dict(r,Dim1="F")]),{("EGY",2017):0})
        self.assertRaises(ValueError,parse,[r,r])
        self.assertRaises(ValueError,parse,[dict(r,TimeDim=2017.5)])

    def test_alternate_offline_and_corruption(self):
        cache = Cache(self.root)
        url = BANK.format("SH.MED.PHYS.ZS")
        def transfer(route,path,*args,**kwargs):
            if route!=url:
                raise NetworkError("Unavailable")
            row = dict(indicator=dict(id="SH.MED.PHYS.ZS"),countryiso3code="EGY",date="2017",value=1.25)
            path.write_text(json.dumps([dict(pages=1,total=1),[row]]))
            return dict(bytes=path.stat().st_size)
        def run():
            return global_health(cache,["EGY"],2017,lambda:None)
        with patch("survey_tools.geo_store.transfer",transfer),patch("survey_tools.geo_store.wait"):
            report=run()
            self.assertEqual(report["rows"][0]["value"],12.5)
            self.assertTrue(report["rows"][0]["evidence"]["alternative"])
            self.assertIn(["EGY","doctors"],report["missing"])
            cache.offline=True
            self.assertEqual(run()["rows"][0]["value"],12.5)
            next(self.root.glob("*.blob")).write_bytes(b"broken")
            self.assertFalse(run()["rows"])
            cache.offline=False
            self.assertEqual(run()["rows"][0]["value"],12.5)

    def test_throttle_and_cancel(self):
        failures=[]
        with patch("survey_tools.geo_store.transfer",side_effect=Throttled("slow",60)) as fetch:
            retrieve(Cache(self.root),[(WHO+"Indicator","json",catalogue)],failures,lambda:None)
            self.assertEqual(failures[0]["reason"],"throttled")
            self.assertEqual(fetch.call_count,1)
        def stop():
            raise InterruptedError
        self.assertRaises(InterruptedError,retrieve,Cache(self.root),[(MOH,"health_csv",None)],[],stop)

    def test_moh_reject_partial(self):
        self.path.write_text("date,state,district,type,beds\n2020-01-01,Malaysia,All,all,50\n")
        self.assertRaises(ValueError,malaysia_beds,self.path,False,lambda:None)

    def test_local_health(self):
        scope=["EGY",1,2017]
        pop={"EG02":5000,"EG01":0}
        for name,unit in (("beds","beds"),("nurses","people"),("doctors","people"),
                          ("clinics","sites"),("pharmacies","sites"),("hospitals","sites")):
            row=dict(scope=scope,kind="synthetic",measure="count",unit=unit,publisher="QA",
                     reference="test",values={"EG02":3,"EG01":0})
            item=dict(domain="health",id=name,unit=unit,measure="count",sources=[dict(row,unit="wrong"),row])
            columns,info=mapped(dict(indicators=[item],targets={name:4}),scope,pop,{},False,lambda:None)
            self.assertEqual(columns[name+"_rate"],{"EG02":6})
            self.assertEqual(columns[name+"_balance"],{"EG02":1})
            self.assertEqual(info[name]["selected"],1)
