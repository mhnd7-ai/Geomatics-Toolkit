"""Controlled native cells on real boundaries, without requiring provider downloads."""
import math

import numpy as np
from osgeo import gdal, osr
from qgis.core import QgsGeometry, QgsRectangle, QgsVariantUtils, QgsProcessingException

from checks import check, options, prepare, record

PRODUCTS = [
    ("GPW", "gpw_v4_population_count_rev11_2020_30_sec.tif", -9999),
    ("GHSL", "GHS_POP_E2020_GLOBE_R2023A_4326_30ss_V1_0_R6_C22.tif", -200),
]


def write(path, x, y, values, nodata, step=1/120):
    rows, cols = values.shape
    ds = gdal.GetDriverByName("GTiff").Create(str(path), cols, rows, 1, gdal.GDT_Float64)
    ref = osr.SpatialReference()
    ref.ImportFromEPSG(4326)
    ds.SetProjection(ref.ExportToWkt())
    ds.SetGeoTransform((x, step, 0, y, 0, -step))
    band = ds.GetRasterBand(1)
    band.SetNoDataValue(nodata)
    band.WriteArray(values)
    ds.FlushCache()


def verify(tmp):
    from worldpop_test import density
    cache, opts = options(tmp)
    base = tmp/"native"
    rows = [record(QgsGeometry.fromRect(QgsRectangle(a/120, 0, b/120, 1/120)),
                   "local", "EGY", 1, "test", str(i), str(i))
            for i, (a, b) in enumerate([(.25, .75), (.75, 2), (2, 3), (3, 5)])]
    prepare(cache, check, check, rows, dict(opts, source="coverage"), base)
    for name, filename, nodata in PRODUCTS:
        path = tmp/filename
        values = np.array([[100., 20., 0., 7., nodata]])
        write(path, 0, 1/120, values, nodata)
        info, features = density(base, tmp/name, WORLDPOP="", COUNT_GRID=str(path))
        by = {f["code"]: f for f in features}
        assert info["count_grid"]["name"] == name and info["count_grid"]["year"] == 2020
        assert info["count_grid"]["complete"] == 3
        for key, expected in enumerate([50, 45, 0]):
            assert math.isclose(by[str(key)]["wp_total"], expected)
        assert QgsVariantUtils.isNull(by["3"]["wp_total"])
        assert math.isclose(by["3"]["wp_observed"], 7)
        assert math.isclose(by["3"]["wp_fraction"], .5)
        for i, (file, value, step) in enumerate([
                ("population_density.tif", 1, 1/120), (filename, -1, 1/120),
                (filename, np.nan, 1/120), (filename, 1, 1/100)]):
            values[0, 0] = value
            write(tmp/file, 0, 1/120, values, nodata, step)
            dest = tmp/(name+"-bad-"+str(i))
            try:
                density(base, dest, WORLDPOP="", COUNT_GRID=str(tmp/file))
            except QgsProcessingException:
                assert not dest.exists()
            else:
                raise AssertionError(dest)
        print(name, "fraction, NoData, zero and rejection cases passed", flush=True)


def international(tmp, base, code, polygon):
    from worldpop_test import density
    p = polygon.pointOnSurface().asPoint()
    x, y = math.floor(p.x()*120)/120, math.ceil(p.y()*120)/120
    box = QgsGeometry.fromRect(QgsRectangle(x, y-3/120, x+3/120, y))
    expected = polygon.intersection(box).area() * 14400 * 10
    import processing
    table = tmp/(code+"-comparison.csv")
    value = round(expected)+100
    table.write_text("code,year,official,worldpop,ghsl,gpw,worldpop_coverage,ghsl_coverage,gpw_coverage\n"
                     f"{code},2020,{value},{value+5},{value-5},{value+10},1,1,1\n"
                     f"{code},2025,{value},10,20,30,0.99,1,1\n", encoding="utf-8")
    result = processing.run("surveytools:population_accuracy", dict(TABLE=str(table), OUTPUT=str(tmp/(code+"-accuracy"))))
    import json
    from pathlib import Path
    years = json.loads(Path(result["JSON"]).read_text())["years"]
    assert years["2020"]["common_sample"]["ghsl"]["bias"] == -5
    assert years["2020"]["model_pairs"]["gpw_minus_ghsl"]["rmse"] == 15
    assert years["2025"]["against_official"]["worldpop"]["n"] == 0
    assert years["2025"]["common_codes"] == []
    assert years["2025"]["masked_as_zero_scenario"]["pairs"]["gpw_minus_ghsl"]["bias"] == 10
    if code == "MEX":
        from cloud import native54
        native54(base,tmp)
        boroughs = Path(__file__).resolve().parents[2]/"docs/qa/phase4c4f54/boroughs.csv"
        r54 = processing.run("surveytools:population_accuracy",dict(TABLE=str(boroughs),OUTPUT=str(tmp/"fourway")))
        scores54 = json.loads(Path(r54["JSON"]).read_text())["years"]["2020"]["common_sample"]
        assert all(s["n"] == 8 for s in scores54.values())
        print("F5.4 four-way passed",flush=True)
        from official55 import verify55
        verify55(tmp,boroughs.parents[1]/"phase4c4f55")
        real = Path(__file__).resolve().parents[2]/"docs/qa/phase4c4f5/matched2020.csv"
        run = processing.run("surveytools:population_accuracy", dict(TABLE=str(real), OUTPUT=str(tmp/"mex-real")))
        measured = json.loads(Path(run["JSON"]).read_text())["years"]["2020"]
        assert measured["common_codes"] == []
        scores = measured["masked_as_zero_scenario"]["scores"]
        for source, expected_pct in (("gpw",4.71876), ("worldpop",6.91312), ("ghsl",8.54964)):
            assert scores[source]["n"] == 5
            assert abs(scores[source]["mape_pct"]-expected_pct) < 0.00001
        assert measured["absolute_error_lower_bounds"]["worldpop"]["mape_pct"] < 4.70
        print("F5.1 Mexico 2020 measured scenario passed",flush=True)
        from mask_audit import audit
        source, mirror = tmp/"original.tif", tmp/"masked.tif"
        write(source, 0, 1, np.array([[0., .75, 10., -9999.]]), -9999)
        write(mirror, 0, 1, np.array([[-9999., -9999., 10., -9999.]]), -9999)
        report = audit(source, mirror)
        assert report["masked_positive"] == report["masked_zero"] == report["masked_unknown"] == 1
        assert report["omitted_sum"] == .75
        write(mirror, 1/240, 1, np.zeros((1,3)), -9999)
        try:
            audit(source, mirror)
        except ValueError:
            pass
        else:
            raise AssertionError("Accepted half-cell shift")
        run = processing.run("surveytools:population_accuracy", dict(
            TABLE=str(real.with_name("countries2020.csv")), OUTPUT=str(tmp/"countries-real")))
        nation = json.loads(Path(run["JSON"]).read_text())["years"]["2020"]
        assert nation["common_codes"] == []
        assert nation["partial_sources"]["LIE"] == ["ghsl","worldpop"]
        assert nation["partial_sources"]["SGP"] == ["ghsl","gpw","worldpop"]
        scenario = nation["masked_as_zero_scenario"]
        assert scenario["codes"] == ["LIE","LUX","SGP"]
        for source, pct in (("worldpop",18.27093), ("ghsl",1.84114), ("gpw",9.63199)):
            assert abs(scenario["scores"][source]["mape_pct"]-pct) < 0.00001
        print("F5.2 mask and national scenarios passed",flush=True)
        for group, size, pct in (("countries",3,2.20745), ("mexico",5,10.90880), ("regions",6,None)):
            path = real.parents[1]/"phase4c4f53"/(group+".csv")
            result53 = processing.run("surveytools:population_accuracy", dict(
                TABLE=str(path), OUTPUT=str(tmp/("native-"+group))))
            year = json.loads(Path(result53["JSON"]).read_text())["years"]["2020"]
            assert len(year["complete_counts"]) == size and not year["common_codes"]
            assert all("ghsl" in row and "worldpop" not in row for row in year["complete_counts"].values())
            score53 = year["against_official"]["ghsl"]
            if pct is None:
                assert score53["n"] == 0
                assert round(year["complete_counts"]["EG-Alexandria"]["ghsl"]) == 6275290
            else:
                assert score53["n"] == size and abs(score53["mape_pct"]-pct) < .00001
            print("F5.3 Earth Engine replay passed",group,size,flush=True)
    audit55 = processing.run("surveytools:population_accuracy", dict(TABLE=str(table), BASELINE=str(table), OUTPUT=str(tmp/(code+"-audit55"))))
    assert json.loads(Path(audit55["JSON"]).read_text())["years"]["2020"]["boundary_review"]["common_codes"] == [code]
    print("F5.5 paired code passed",code,flush=True)
    print("F5.1 coverage passed",code,flush=True)
    print("F5 paired counts passed",code,flush=True)
    assert expected > 0
    from cloud import verify_drive
    local = verify_drive(tmp, (x,y,code))
    _, returned = density(base, tmp/(code+"-returned"), WORLDPOP="", COUNT_GRID=str(local), METRIC=5)
    assert math.isclose(returned[0]["wp_observed"], expected, rel_tol=1e-7)
    for name, filename, nodata in PRODUCTS:
        path = tmp/filename
        write(path, x, y, np.full((3, 3), 10.), nodata)
        info, features = density(base, tmp/(code+"-"+name), WORLDPOP="", COUNT_GRID=str(path), METRIC=5)
        f = features[0]
        assert info["count_grid"]["incomplete"] == 1 and QgsVariantUtils.isNull(f["wp_total"])
        assert math.isclose(f["wp_observed"], expected, rel_tol=1e-7)
        assert math.isclose(f["wp_fraction"], expected / (144000 * polygon.area()), rel_tol=1e-7)
        print(name, "partial coverage passed", code, flush=True)


def real_tiles(tmp, folder):
    """Optional external WFP files. Compare native pixels against packaged Processing."""
    from worldpop_test import density
    cache, opts = options(tmp)
    probes = {"R6_C21": (29.91, 31.20), "R6_C22": (31.24, 30.05),
              "R4_C19": (4.90, 52.37), "R5_C22": (32.86, 39.93)}
    tiles = sorted(folder.glob("GHS_POP_E2025_GLOBE_R2023A_4326_3ss_V1_0_*.tif"))
    assert tiles
    for path in tiles:
        tag = path.stem.split("V1_0_")[1]
        lon, lat = probes[tag]
        ds = gdal.Open(str(path))
        west, dx, _, north, _, dy = ds.GetGeoTransform()
        i, j = int((lon-west)/dx), int((lat-north)/dy)
        expected = math.fsum(ds.GetRasterBand(1).ReadAsArray(i, j, 8, 8).flat)
        assert expected > 0
        ds = None
        box = QgsRectangle(west+i*dx, north+(j+8)*dy, west+(i+8)*dx, north+j*dy)
        rows = [record(QgsGeometry.fromRect(box), "local", "TEST", 1, "window", tag, tag)]
        base = tmp/("window-"+tag)
        prepare(cache, check, check, rows, dict(opts, source="coverage"), base)
        info, features = density(base, tmp/("live-"+tag), WORLDPOP="", COUNT_GRID=str(path))
        actual = features[0]["wp_total"]
        print("GHSL real 64 cells", tag, expected, actual, flush=True)
        assert info["count_grid"]["projection"] and math.isclose(actual, expected, rel_tol=1e-7)


def live_sample(tmp):
    """Optional pinned Alexandria sample for --world. No remote data in offline tests."""
    import hashlib
    import http.client

    folder = tmp/"wfp"
    folder.mkdir()
    path = folder/"GHS_POP_E2025_GLOBE_R2023A_4326_3ss_V1_0_R6_C21.tif"
    connection = http.client.HTTPSConnection("data.source.coop", timeout=45)
    try:
        connection.request("GET", "/wfp/jrc-ghsl-pop/r2023/" + path.name)
        response = connection.getresponse()
        if response.status != 200:
            print("GHSL sample unavailable", response.status, flush=True)
            return
        data = response.read(35 * 1024**2)
    except (OSError, http.client.HTTPException) as exc:
        print("GHSL sample unavailable", type(exc).__name__, flush=True)
        return
    finally:
        connection.close()
    if hashlib.sha256(data).hexdigest() != "dc3ead4a452cf4dc789c79f3718294ccc4bf64ea87a60b39a6af7837dd9565cb":
        raise AssertionError("Unexpected WFP sample digest")
    path.write_bytes(data)
    del data
    real_tiles(tmp, folder)


def sources(tmp, live):
    from survey_tools.census_table import CAPMAS
    from survey_tools.population_sources import requests_for
    from worldpop_test import density
    cache, opts = options(tmp)

    def area(name, boxes):
        rows = [record(QgsGeometry.fromRect(QgsRectangle(*box)), "local", "EGY", 1,
                       "test", code, code) for code, box in boxes]
        base = tmp/name
        prepare(cache, check, check, rows, dict(opts, source="coverage"), base)
        return base

    assert len(CAPMAS) == 27 and sum(CAPMAS.values()) == 94798827
    base = area("egy", [("EG-ALX", (29.90,31.18,29.95,31.22)), ("EG-C", (31.2,30,31.3,30.1))])
    from selection6 import known
    known(tmp,base)
    info, fs = density(base, tmp/"capmas", WORLDPOP="", POP_SOURCE=3)
    assert {f["code"]: f["census_total"] for f in fs} == {"EG-ALX":5163750, "EG-C":9539673}
    assert info["census"]["year"] == 2017
    import processing
    import json
    task = processing.run("surveytools:earth_engine_gpw", dict(
        AREAS=str(base/"coverage/data.gpkg"), YEAR=4, OUTPUT=str(tmp/"ee")))
    script = (tmp/"ee/export.js").read_text()
    receipt = json.loads((tmp/"ee/task.json").read_text())
    assert "crsTransform: nativeGrid.transform" in script and "EG-ALX" not in script
    assert not receipt["submitted"] and receipt["year"] == 2020 and task["SCRIPT"]
    base = area("seam", [("A", (0,0,4/120,1/120))])
    ee_path = tmp/receipt["expected_file"]
    write(ee_path, 0, 1/120, np.full((1,4), 5.), -9999)
    info, fs = density(base, tmp/"ee-return", WORLDPOP="", COUNT_GRID=str(ee_path))
    assert info["count_grid"]["distribution"] == "Earth Engine" and math.isclose(fs[0]["wp_total"], 20)
    print("Earth Engine local task and simulated return passed", flush=True)
    folder = tmp/"tiles"
    folder.mkdir()
    for col in (1, 2):
        path = folder/f"GHS_POP_E2020_GLOBE_R2023A_4326_30ss_V1_0_R1_C{col}.tif"
        write(path, (col-1)*2/120, 1/120, np.full((1,2), col), -200)
    info, fs = density(base, tmp/"mosaic", WORLDPOP="", TILES=str(folder))
    assert math.isclose(fs[0]["wp_total"], 6) and len(info["count_grid"]["tiles"]) == 2
    for i, offset in enumerate([0, 1.5, 3]):
        write(path, offset/120, 1/120, np.full((1,2), 2), -200)
        try:
            _, fs = density(base, tmp/f"shift{i}", WORLDPOP="", TILES=str(folder))
        except QgsProcessingException:
            assert i < 2
        else:
            assert i == 2 and QgsVariantUtils.isNull(fs[0]["wp_total"])
            assert math.isclose(fs[0]["wp_fraction"], .75)
    print("CAPMAS, seam, overlap, alignment and gap passed", flush=True)
    bounds = (29.98,31.18,30.01,31.20)
    assert len(requests_for(bounds, 1)) == 2
    if live:
        base = area("alexandria", [("A", bounds)])
        for provider in (2, 1):
            try:
                info, fs = density(base, tmp/f"remote{provider}", WORLDPOP="", POP_SOURCE=provider)
            except QgsProcessingException as exc:
                if not any(m in str(exc) for m in ("Provider HTTP", "Network unavailable", "Provider cooldown")):
                    raise
                print("::warning::Remote sample unavailable", provider, flush=True)
                continue
            if provider == 1:
                assert len(info["count_grid"]["tiles"]) == 2
            else:
                assert info["count_grid"]["version"] == "Revision 11 adjusted"
            assert fs[0]["wp_total"] > 0
            print("Auto population", info["count_grid"]["name"], fs[0]["wp_total"], flush=True)
