import json
from pathlib import Path

import processing
from qgis.core import QgsVectorLayer

# Controlled windows for live provider checks. Not administrative boundaries.
WINDOWS = {
    "EGY": (29.85,31.15,30.05,31.31),
    "USA": (-74.05,40.67,-73.9,40.82),
    "IRL": (-6.4,53.28,-6.13,53.42),
    "CAN": (-79.5,43.60,-79.32,43.77),
    "GBR": (-3.32,55.89,-3.08,56.0),
    "RWA": (29.96,-2.05,30.20,-1.86),
}


def run(tmp,iso,offline=False):
    a,b,c,d = WINDOWS[iso]
    area = tmp/(iso+".geojson")
    area.write_text(json.dumps(dict(type="FeatureCollection",features=[dict(type="Feature",
        properties=dict(name=iso),geometry=dict(type="Polygon",coordinates=[[[a,b],[c,b],[c,d],[a,d],[a,b]]]))])))
    extra = {}
    if iso == "EGY":
        from osgeo import gdal, osr
        path = str(tmp/"scenario.tif")
        ds = gdal.GetDriverByName("GTiff").Create(path,10,10,1,gdal.GDT_Int16)
        ds.SetGeoTransform((a,(c-a)/10,0,d,0,(b-d)/10))
        ref = osr.SpatialReference()
        ref.ImportFromEPSG(4326)
        ds.SetProjection(ref.ExportToWkt())
        ds.GetRasterBand(1).Fill(600)
        ds = None
        extra["SECONDS"] = path
    out = processing.run("surveytools:health_access_atlas",dict(**extra,ISO=iso,AREAS=str(area),NAME="name",
                         OSM=iso not in ("USA","CAN"),OFFLINE=offline,OUTPUT=str(tmp/(iso+"-atlas"))))
    audit = json.loads(Path(out["JSON"]).read_text())
    stats = audit["areas"][0]
    assert stats["model_minutes"] == (10 if extra else None)
    assert stats["count"]>0 and stats["meters"]>=0
    assert abs(stats["minutes"]-stats["meters"]*.012)<1e-7
    assert Path(out["PDF"]).read_bytes().startswith(b"%PDF")
    for k in ("POINTS","RADII"):
        layer = QgsVectorLayer(out[k],k,"ogr")
        assert layer.isValid() and layer.featureCount()==audit["sites"]
    print("F8.2.1",iso,stats["count"],list(audit["receipts"]),out["PDF"],flush=True)


def administrative(tmp, iso, folder, expected):
    field = json.loads((folder/"source.json").read_text())["boundaries"]["key"]
    result = processing.run("surveytools:health_access_atlas",dict(
        ISO=iso, AREAS=str(folder/"data.gpkg"), NAME=field, OSM=True, OFFLINE=True, GLOBAL_CHECK=True,
        ARABIC=iso=="EGY", OUTPUT=str(tmp/(iso+"-admin"))))
    report = json.loads(Path(result["JSON"]).read_text())
    assert len(report["areas"]) == expected and report["sites"] > 0
    assert report["national"]["iso"] == iso and report["national"]["national_only"]
    assert Path(result["PDF"]).read_bytes().rstrip().endswith(b"%%EOF")
    review = processing.run("surveytools:facility_review",dict(POINTS=[result["POINTS"]],OUTPUT=str(tmp/(iso+"-admin-facility-827d"))))
    evidence=json.loads(Path(review["JSON"]).read_text())
    assert evidence["inputs"]==report["sites"]==evidence["retained"]
    print("F8.2.7-D administrative",iso,expected,evidence["decisions"],flush=True)
    print("F8.2.1 administrative",iso,expected,report["sites"],flush=True)


def acceptance(tmp):
    live_satellite(tmp)
    world_coverage(tmp)
    for iso in WINDOWS:
        run(tmp,iso)
    for iso,folder,n in [("EGY","expanded-EGY2017",27),("IRL","f73-IRL",26),("GBR","f73-GB-SCT",32)]:
        administrative(tmp,iso,tmp/folder,n)


def world_coverage(tmp):
    output = processing.run("surveytools:country_coverage",dict(OUTPUT=str(tmp/"world195")))
    report = json.loads(Path(output["JSON"]).read_text())
    assert len(report["countries"]) == 195
    assert all(row["available_of_6"] <= 6 for row in report["countries"])
    cap = report["national"]["capmas_hospitals"]
    if cap["year"] == 2024:
        assert cap["value"] == 1830 and len(cap["governorates"]) == 27
        assert cap["governorates"]["Alexandria"]["total"] == 137
    from collections import Counter
    assert all(r["recent_of_6"]<=r["documented_of_6"]<=6 for r in report["countries"])
    assert all(r["office_reference"] or r["alternative_reference"] for r in report["countries"])
    print("F8.2.5 regions",dict(Counter(r["iso"] for r in report["regional"])),flush=True)
    print("F8.2.5 Egypt",cap["year"],cap.get("origin","parsed_pdf"),flush=True)
    print("F8.2.5 live",report["coverage"],"HDX",sum("osm_extract" in r for r in report["countries"]),flush=True)
    from survey_tools.facility_indicators import FIELDS
    print("F8.2.7-D coverage",{k:sum(k in row for row in report["countries"]) for k in FIELDS.values()},flush=True)
    print("F8.2.7-E observed countries",sum(any(k in r for k in FIELDS.values()) for r in report["countries"]),flush=True)
    print("F8.2.7-C official sources", {r["iso"]: [r.get("schools"),r.get("authorized_beds")] for r in report["countries"] if r["iso"] in ("SGP","PHL")},flush=True)
    import check826
    check826.verify(tmp/"world195", report)


def live_satellite(tmp):
    """Public city controls in Alexandria and Colombo, not facility identities."""
    source = tmp / "screening-controls.geojson"
    source.write_text(json.dumps({"type":"FeatureCollection","features":[
        {"type":"Feature", "properties":{}, "geometry":{"type":"Point","coordinates":xy}}
        for xy in [(29.92,31.20),(79.86,6.93)]]}))
    previous = None
    for i in range(2):
        result = processing.run("surveytools:facility_satellite",dict(
            POINTS=str(source),MODE=0 if not i else 2,OFFLINE=bool(i),TILE_LIMIT=2,
            OUTPUT=str(tmp/("satellite-control-"+str(i)))))
        report = json.loads(Path(result["JSON"]).read_text())
        assert report["by_source"] == {"worldcover_2021":2}, report
        values = [r["properties"]["esa_class"]
                  for r in json.loads(Path(result["SITES"]).read_text())["features"]]
        assert values[0] == 50 and all(v is not None for v in values)
        assert previous is None or previous == values
        previous = values
    print("F8.2.7-C live ESA and offline fallback, Alexandria and Colombo",previous,flush=True)
