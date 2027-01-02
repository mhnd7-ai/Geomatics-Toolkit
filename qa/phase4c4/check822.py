"""Offline synthetic windows, not administrative boundaries."""
import csv
import json
from pathlib import Path
from unittest.mock import patch

import processing
from osgeo import gdal, osr
from survey_tools.facility_sources import site
from access821 import WINDOWS


def exercise(root):
    from check827h import exercise as atlas_h
    atlas_h(root)
    from check827e import exercise as test_optical
    test_optical(root)
    from qgis.core import QgsApplication
    algorithm = QgsApplication.processingRegistry().algorithmById("surveytools:country_coverage")
    assert algorithm.parameterDefinition("DISCOVERY").defaultValue() is False
    trial = processing.run("surveytools:country_coverage", dict(
        OFFLINE=True, DISCOVERY=True, OUTPUT=str(root/"discovery827")))
    trial_report = json.loads(Path(trial["JSON"]).read_text())
    assert "facility_leads" in trial_report and "government_schools" in trial_report
    assert len(trial_report["official_watch"]) == 195
    services = {r["iso3"]: r for r in trial_report["services"]}
    assert len(services) == 195
    assert len(trial_report["refresh_priorities"]) == 195
    assert services["PSE"]["hospitals"] == 93 and services["PSE"]["hospitals_year"] == 2022
    assert services["PSE"]["schools"] == 3190 and services["RWA"]["hospitals"] == 70
    for iso, expected in (("UGA",181), ("LIE",3), ("KIR",4), ("TUV",1), ("BRA",6610), ("PAN",62), ("SGP",31)):
        assert services[iso]["hospitals"] == expected or (iso == "SGP" and services[iso]["hospitals_year"] > 2025)
    jo = services["JOR"]
    assert (jo["schools"], jo["public_universities"], jo["private_universities"]) == (7703, 15, 36)
    assert services["TUR"]["museums"] == 664 and services["TUR"]["archaeological_sites"] == 26901
    areas = [r for r in trial_report["regional"] if r["iso"] == "JOR" and r["indicator"] == "hospitals"]
    assert len(areas) == 12 and sum(r["value"] for r in areas) == jo["hospitals"] == 121
    assert Path(trial["JSON"]).with_name("services195.csv").is_file()
    print("F8.2.7-F verified 195 country rows, Jordan 12 governorates, education and Turkish culture", flush=True)
    frozen = Path(__file__).resolve().parents[2] / "docs/phase4/services827f"
    with (frozen / "services195.csv").open(encoding="utf-8-sig") as f:
        lookup = {r["iso3"]:r for r in csv.DictReader(f)}
    with (frozen / "service_regions.csv").open(encoding="utf-8-sig") as f:
        regions = list(csv.DictReader(f))
    assert set(lookup) == set(services)
    assert sum(bool(r["hospitals"]) for r in lookup.values()) == 73
    for iso, metric, count in (("FRA","registry_schools",18), ("BHR","registry_universities",4),
                               ("QAT","public_school_level_records",8), ("JOR","hospitals",12),
                               ("IDN","hospitals",38), ("SGP","schools",5), ("PHL","hospitals",17)):
        entries = {r["area"]:int(r["value"]) for r in regions if r["iso3"] == iso and r["indicator"] == metric}
        assert len(entries) == count and sum(entries.values()) == int(lookup[iso][metric]), (iso, metric, entries)
    print("F8.2.7-F frozen country totals reconciled to 7 regional tables",flush=True)
    assert services["BTN"]["hospitals"] == 59 and services["BRN"]["hospitals"] == 7
    assert services["EGY"]["private_universities"] == 36
    districts = [x for x in trial_report["service_rows"] if x[0]=="BRN" and x[1]=="schools" and x[6]]
    assert len(districts)==4 and sum(x[2] for x in districts)==services["BRN"]["schools"]==259
    cards = Path(trial["CARDS"]).read_text(encoding="utf8")
    assert "Brunei Muara" in cards and "Bhutan NSB" in cards and "__DATA__" not in cards
    print("F8.2.7-G verified Egypt, Bhutan, four Brunei districts and offline cards",flush=True)
    print("F8.2.7-A discovery option and offline execution passed", flush=True)
    output = processing.run("surveytools:country_coverage",dict(OFFLINE=True,OUTPUT=str(root/"audit195")))
    report = json.loads(Path(output["JSON"]).read_text())
    assert len({r["iso"] for r in report["countries"]}) == 195
    print("F8.2.5 offline coverage 195",flush=True)
    for iso, (a,b,c,d) in WINDOWS.items():
        folder = root/("check822-"+iso)
        folder.mkdir()
        area = folder/"area.geojson"
        ring = [[a,b],[c,b],[c,d],[a,d],[a,b]]
        area.write_text(json.dumps(dict(type="FeatureCollection",features=[dict(type="Feature",
            properties=dict(name=iso),geometry=dict(type="Polygon",coordinates=[ring]))])))
        ref = folder/"table.csv"
        ref.write_text("iso,year,unit,count,source,family,license\n"+iso+",2022,hospitals,9,test,A,fixture\n")
        path = str(folder/"built.tif")
        ds = gdal.GetDriverByName("GTiff").Create(path,10,10,1,gdal.GDT_Float32)
        ds.SetGeoTransform((a,(c-a)/10,0,d,0,(b-d)/10))
        crs = osr.SpatialReference()
        crs.ImportFromEPSG(4326)
        ds.SetProjection(crs.ExportToWkt())
        ds.GetRasterBand(1).Fill(.25)
        ds = None
        rows = [site("sample","Test","hospital",(a+c)/2,(b+d)/2,"fixture")]
        roster = folder/"roster.csv"
        roster.write_text(f"iso,area,official_id,uid\n{iso},{iso},1,sample\n{iso},{iso},2,\n")
        with patch("survey_tools.facility_atlas.discover",return_value=(rows,dict(failures=[],country=iso,references={},receipts={}))):
            out = processing.run("surveytools:health_access_atlas",dict(ISO=iso,AREAS=str(area),NAME="name",
                GLOBAL_CHECK=True,ROSTER=str(roster),COVER_CHECK=True,TILE_LIMIT=6,REFERENCE=str(ref),BUILT=path,OFFLINE=True,OUTPUT=str(folder/"out")))
        audit = json.loads(Path(out["JSON"]).read_text())
        assert audit["national"]["iso"] == iso and audit["reference"]["rows"][0]["value"] == 9
        assert audit["areas"][0]["count"] == 1
        assert audit["areas"][0]["built_up"]["mean_fraction"] == .25
        assert (Path(out["JSON"]).parent/"mapped_regions.csv").is_file()
        assert audit["hospital_coverage"]["pct"] == 50
        assert audit["worldcover"]["valid"]+audit["worldcover"]["missing"] == 1
        sample=folder/"extra.geojson"
        props=[dict(uid=str(i),provider="extra",name=n+" "+k,category=k) for i,(n,k) in enumerate((n,k) for k in ("school","hospital") for n in ("Red","Blue","Gold"))]
        props.extend([dict(uid="test2",provider="extra",name="Test",category="hospital"),dict(uid="test3",provider="extra",name="Green School",category="unknown")])
        sample.write_text(json.dumps(dict(type="FeatureCollection",features=[dict(type="Feature",properties=p,geometry=dict(type="Point",coordinates=[(a+c)/2,(b+d)/2])) for p in props])))
        reviewed=processing.run("surveytools:facility_review",dict(POINTS=[out["POINTS"],str(sample)],OUTPUT=str(folder/"review")))
        evidence=json.loads(Path(reviewed["JSON"]).read_text())
        assert evidence["retained"]==8 and evidence["decisions"]["suggested"]==1
        assert json.loads(Path(reviewed["SITES"]).read_text())["features"][-1]["properties"]["suggestion"]=="school"
        print("F8.2.7-D",iso,evidence["decisions"],flush=True)
        print("F8.2.5 offline",iso,flush=True)
        # Real Processing and cache paths, synthetic point and simulated Earth Engine response.
        target = "surveytools:facility_satellite"
        params = dict(POINTS=out["POINTS"], MODE=1, PROJECT="test-project", YEAR=2025)
        with patch("survey_tools.geo_store.default_root",return_value=folder/"cache"), \
                patch("survey_tools.earth_engine_cloud.sdk") as sdk, \
                patch("survey_tools.dynamic_world.expression") as query:
            query.return_value.getInfo.return_value={"features":[{"properties":{
                "slot":0,"prior":.15,"current":.65,"prior_n":6,"current_n":8}}]}
            for attempt in range(2):
                checked = processing.run(target,dict(params,OFFLINE=bool(attempt),
                                         OUTPUT=str(folder/f"dw{attempt}")))
                props=json.loads(Path(checked["SITES"]).read_text())["features"][0]["properties"]
                assert props["source"]=="dynamic_world" and abs(props["dw_change"]-.5)<1e-8
                assert props["esa_class"] is None
            assert sdk.call_count==query.call_count==1
            missing=processing.run(target,dict(params,YEAR=2024,MODE=2,OFFLINE=True,
                                   OUTPUT=str(folder/"missing")))
            assert json.loads(Path(missing["JSON"]).read_text())["by_source"]=={"missing":1}
            assert sdk.call_count==1
        print("F8.2.7-C simulated Earth Engine, offline replay and missing data",iso,flush=True)
