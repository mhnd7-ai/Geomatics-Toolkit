"""Packaged integration. Live publisher data kept separate from controlled examples."""
import json
import math
from pathlib import Path
import processing
from qgis.core import QgsVectorLayer, QgsVariantUtils


def tables(tmp):
    for mode in (0,1):
        params = dict(MODE=mode,ISO="EGY,USA,JPN,AUS,BRA",YEAR=2020)
        if mode:
            params["TARGET"] = 20
        for offline in (False,True):
            out = processing.run("surveytools:health_tables",dict(params,OFFLINE=offline,
                                 OUTPUT=str(tmp/f"tables-{mode}-{offline}")))
            report = json.loads(Path(out["JSON"]).read_text())
            rows = {(r["area"],r["indicator"]):r["value"] for r in report["rows"]}
            assert all(r["year"]==2020 for r in report["rows"])
            if mode:
                assert len(rows)==16 and sum(rows.values())==48305
                johor = next(r for r in report["rows"] if r["area"]=="Johor")
                assert johor["value"]==5270 and johor["population"]==4009700 and johor["balance"]==-2750
            else:
                assert rows["EGY","doctors"]>0 and rows["JPN","nurses_midwives"]>0
                assert rows["BRA","beds_rate"]>0 and rows["USA","doctors_rate"]>0
                assert rows["AUS","doctors"]>0
            if offline:
                assert rows==first
            else:
                first=rows
            print("F8.2", "MOH/DOSM" if mode else "WHO/global",len(rows),
                  "missing",len(report["missing"]),"offline",offline,flush=True)


def regional(tmp,result,scope,people,key,item):
    tag = scope[0]+str(scope[2])
    catalog = tmp/(tag+"-health.json")
    catalog.write_text(json.dumps(dict(indicators=[item],targets=dict(clinics=1.25))))
    out = processing.run("surveytools:health_services",dict(SOURCE=result["JSON"],CATALOG=str(catalog),
                         PARTIAL=True,OUTPUT=str(tmp/("health-"+tag))))
    audit = json.loads(Path(out["JSON"]).read_text())
    layer = QgsVectorLayer(out["GPKG"],"health","ogr")
    rows = {str(f[key]):f for f in layer.getFeatures()}
    assert rows.keys()==people.keys()
    assert audit["indicators"]["clinics"]["declared_kind"]=="synthetic"
    for i,code in enumerate(sorted(rows)):
        assert math.isclose(rows[code]["f8_clinics_rate"],10000*i/people[code])
        assert rows[code]["f8_clinics_balance"]==i-math.ceil(people[code]/8000)
    if scope[0]=="USA":
        assert rows["06"]["f8_hospitals"]=={2010:481,2020:572}[scope[2]]
        assert rows["06"]["f8_pharmacies_drugstores"]>0 and rows["06"]["f8_outpatient_centers"]>0
        assert QgsVariantUtils.isNull(rows["72"]["f8_hospitals_rate"])
        print("F8.2 real CBP",tag,"51 covered, PR NULL",flush=True)
    print("F8.2 service rates and balances",tag,len(rows),"controlled",flush=True)


def recovery():
    from survey_tools.geo_store import Cache, NetworkError
    from survey_tools.health_data import WHO, MOH, malaysia, global_health

    class Outage(Cache):
        def fetch(self,url,*args,**kwargs):
            if url==MOH or url.startswith(WHO):
                raise NetworkError("Controlled outage")
            return super().fetch(url,*args,**kwargs)

    cache = Outage(download_mb=24)
    states = malaysia(cache,2020,20,lambda:None)
    assert sum(r["value"] for r in states["rows"])==48305
    assert all(r["evidence"]["alternative"] for r in states["rows"])
    alt = global_health(cache,["EGY","USA","JPN"],2020,lambda:None)
    assert all(r["source"]=="World Bank" and r["unit"]=="per 10000" for r in alt["rows"])
    assert any(r["indicator"]=="doctors_rate" for r in alt["rows"])
    assert ["EGY","doctors"] in alt["missing"]
    print("F8.2 simulated outages, live alternative APIs",len(states["rows"]),len(alt["rows"]),flush=True)
