"""Offline end-to-end tests against the extracted plugin."""
import gc
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from qgis.core import (QgsApplication, QgsGeometry, QgsRectangle, QgsVectorLayer,
                       QgsVariantUtils, QgsProcessingException, QgsProcessingContext, QgsProcessingFeedback)
from qgis.PyQt.QtGui import QImage

QgsApplication.setPrefixPath("/usr", True)
app = QgsApplication([], True)
app.initQgis()


def verify(tmp):
    import processing
    from processing.core.Processing import Processing
    from survey_tools.service_workflow import SurveyProvider
    from checks import options, record, prepare, check
    Processing.initialize()
    provider = SurveyProvider()
    registry = QgsApplication.processingRegistry()
    assert registry.addProvider(provider)
    from check822 import exercise
    exercise(tmp)
    cache, opts = options(tmp)
    cache.offline = True
    rows = [record(QgsGeometry.fromRect(QgsRectangle(0, 0, 8, 2)), "local", "TEST", 1, "v", "1", "Test")]

    def build(name, features):
        src = tmp / (name + ".geojson")
        src.write_text(json.dumps(dict(type="FeatureCollection", features=features)))
        prepare(cache, check, check, rows, dict(opts, source="local", input=str(src)), tmp / name)
        return tmp / name / "features/data.gpkg"

    areas = build("areas", [dict(type="Feature", properties=dict(region=i, pop=pop, svc=svc, bad=-1),
                  geometry=json.loads(QgsGeometry.fromRect(QgsRectangle(i, 0, i+1, 1)).asJson()))
                  for i, (pop, svc) in enumerate([(10000, 2), (5000, 0), (0, 3), (None, 1), (1000, None), (500, 1)])])
    points = build("points", [dict(type="Feature", properties=dict(num=i),
                   geometry=dict(type="Point", coordinates=[x, .5]))
                   for i, x in enumerate([.2, .6, 3, 7, 5.5])])
    original = [p.read_bytes() for p in (areas, points)]
    args = dict(AREAS=str(areas), POPULATION="pop", COUNT="svc", THRESHOLD=2)
    def run(name, **overrides):
        params = dict(args, OUTPUT=str(tmp / name))
        params.update(overrides)
        return processing.run("surveytools:population_services", params, context=QgsProcessingContext(), feedback=QgsProcessingFeedback())

    table = tmp / "census.csv"
    header = "code,population,year,source\n"
    records = [f"{i},{i * 10000},2020,تجريبي\n" for i in reversed(range(6))]
    params = dict(CENSUS=str(table), POPULATION="", REGION_KEY="region", METRIC=6)
    table.write_text(header + "".join(records), encoding="utf-8-sig")
    out = run("census", **params)
    data = json.loads(Path(out["JSON"]).read_text())
    assert data["census"]["matched"] == 6 and data["census"]["year"] == 2020
    layer = QgsVectorLayer(out["GPKG"], "census", "ogr")
    joined = {f["region"]: f for f in layer.getFeatures()}
    assert joined[0]["census_total"] == 0 and QgsVariantUtils.isNull(joined[0]["svc_gap"])
    assert joined[1]["svc_gap"] == 2 and joined[3]["census_total"] == 30000
    del layer
    for i, bad in enumerate(["", records[0], "00,0,2020,x", "0,-1,2020,x",
                             "0,1,2021,تجريبي", "0,1,2020,x", "0,1.5,2020,تجريبي"]):
        table.write_text(header + "".join(records[:-1]) + bad, encoding="utf-8")
        name = f"invalid-census-{i}"
        try:
            run(name, **params)
        except QgsProcessingException:
            assert not (tmp / name).exists()
        else:
            raise AssertionError(name)
    print("4C.4-F census totals, gap, zero and rejection cases passed", flush=True)
    for metric in (*range(5), 6):
        out = run(str(metric), METRIC=metric)
        data = json.loads(Path(out["JSON"]).read_text())
        assert data["coverage"] == dict(low=1, adequate=2, unknown=3, review=0)
        assert not QImage(out["PNG"]).isNull()
        layer = QgsVectorLayer(out["GPKG"], "fresh", "ogr")
        assert layer.loadNamedStyle(out["QML"])[1]
        features = {f["region"]: f for f in layer.getFeatures()}
        a = features[0]
        assert a["svc_10k"] == 2 and a["low_cover"] == 0 and a["svc_capita"] == .0002
        assert 12000 < a["area_km2"] < 12500
        assert math.isclose(a["svc_km2"] * a["area_km2"], 2)
        assert math.isclose(a["pop_km2"] * a["area_km2"], 10000)
        assert features[1]["low_cover"] == 1 and features[2]["pop_km2"] == 0
        assert [features[i]["svc_gap"] for i in (0, 1, 5)] == [0, 1, 0]
        assert features[4]["svc_target"] == 1
        for index in (2, 3, 4):
            assert QgsVariantUtils.isNull(features[index]["svc_gap"])
            assert QgsVariantUtils.isNull(features[index]["svc_10k"])
        del layer
    for name, threshold, expected in (("fraction", 2.01, 1), ("decimal", 2.2, 1), ("high", 5, 3)):
        out = run(name, METRIC=6, THRESHOLD=threshold)
        layer = QgsVectorLayer(out["GPKG"], "gap", "ogr")
        a = next(f for f in layer.getFeatures() if f["region"] == 0)
        assert a["svc_gap"] == expected and a["low_cover"] == 1
        del layer
    print("4C.4-D gap, threshold equality, surplus, NULL, QML passed", flush=True)
    out = run("نقاط", COUNT="", POINTS=str(points), METRIC=4)
    report = json.loads(Path(out["JSON"]).read_text())
    assert report["assignment"] == dict(assigned=3, ambiguous=1, outside=1), report
    layer = QgsVectorLayer(out["GPKG"], "regions", "ogr")
    features = {f["region"]: f for f in layer.getFeatures()}
    assert [features[i]["service_count"] for i in (0, 1, 5)] == [2, 0, 1]
    for i in (2, 3):
        assert features[i]["needs_review"] and QgsVariantUtils.isNull(features[i]["service_count"])
    del layer
    for patch in (dict(THRESHOLD=0), dict(COUNT="bad"), dict(COUNT=""), dict(POINTS=str(points)),
                  dict(COUNT="pop"), dict(POPULATION="bad"), dict(OUTPUT=str(tmp/"0"))):
        try:
            run("bad", **patch)
        except QgsProcessingException:
            assert not (tmp/"bad").exists()
        else:
            raise AssertionError(patch)
    mixed = build("mixed", [dict(type="Feature",
        properties=dict(pop=10000, svc=2, region=i, adminCode=9, ADM1_PCODE=42, كود=8),
        geometry=json.loads(QgsGeometry.fromRect(QgsRectangle(lo, 0, hi, 1)).asJson()))
        for i, (lo, hi) in enumerate([(-1, 1), (1, 2)])])
    pristine = mixed.read_bytes()
    for metric in (*range(5), 6):
        out = run("partial" + str(metric), AREAS=str(mixed), METRIC=metric)
        summary = json.loads(Path(out["JSON"]).read_bytes())
        assert summary["partial_polygons"] == 1
        assert summary["coverage"] == dict(low=0, adequate=1, unknown=1, review=1)
        layer = QgsVectorLayer(out["GPKG"], "masked", "ogr")
        clipped, intact = sorted(layer.getFeatures(), key=lambda f: f["region"])
        assert clipped["atlas_partial"] == clipped["needs_review"] == 1
        assert clipped["area_km2"] > 0 and all(QgsVariantUtils.isNull(clipped[k])
            for k in ("pop", "svc", "pop_km2", "svc_km2", "svc_capita", "svc_10k", "low_cover"))
        assert intact["atlas_partial"] == 0 and intact["svc_10k"] == 2
        del layer
    out = run("mixedpoints", AREAS=str(mixed), COUNT="", POINTS=str(points))
    layer = QgsVectorLayer(out["GPKG"], "masked", "ogr")
    clipped = next(f for f in layer.getFeatures() if f["region"] == 0)
    assert clipped["needs_review"] and QgsVariantUtils.isNull(clipped["service_count"])
    del layer
    assert mixed.read_bytes() == pristine
    for name in ("atlas_fid", "atlas_fid_", "atlas_partial", "region", "adminCode", "ADM1_PCODE", "كود"):
        for role in ("POPULATION", "COUNT"):
            try:
                run("blocked", AREAS=str(mixed), **{role: name})
            except QgsProcessingException as exc:
                assert "identifier" in str(exc), (name, exc)
                assert not (tmp / "blocked").exists()
            else:
                raise AssertionError((name, role))
    inherited = build("inherited", [dict(type="Feature",
        properties=dict(admin_population=10000, svc=2, atlas_partial=1),
        geometry=json.loads(QgsGeometry.fromRect(QgsRectangle(1, 0, 2, 1)).asJson()))])
    out = run("inherited-result", AREAS=str(inherited), POPULATION="admin_population")
    assert json.loads(Path(out["JSON"]).read_bytes())["partial_polygons"] == 1
    receipt = mixed.parent / "metadata.json"
    saved = receipt.read_bytes()
    legacy = json.loads(saved)
    del legacy["clip_status_field"]
    receipt.write_text(json.dumps(legacy))
    try:
        run("legacy", AREAS=str(mixed))
    except QgsProcessingException as exc:
        assert "Rebuild" in str(exc) and not (tmp / "legacy").exists()
    else:
        raise AssertionError("Accepted unverified clipping history")
    finally:
        receipt.write_bytes(saved)
    print("4C.4-A1 passed: mixed polygons, five metrics, points, 14 ID refusals, legacy, input integrity")
    from survey_tools.population_services import export
    def stop():
        if any(tmp.glob("tmp*/preview.png")):
            raise InterruptedError
    try:
        export(areas, "pop", "svc", None, 2, "low_cover", tmp/"cancelled",
               QgsProcessingContext().transformContext(), stop)
    except InterruptedError:
        assert not (tmp/"cancelled").exists()
    else:
        raise AssertionError("Expected late cancellation")
    assert original == [p.read_bytes() for p in (areas, points)]
    del features, a
    from duplicates import verify_duplicates
    verify_duplicates(tmp, build, run)
    from worldpop_test import verify_grid
    verify_grid(tmp)
    import os
    from unittest.mock import patch
    from survey_tools import census_table
    us = build("state-polygons", [
        dict(type="Feature", properties=dict(STATEFP=code),
             geometry=json.loads(QgsGeometry.fromRect(QgsRectangle(i, 0, i+1, 1)).asJson()))
        for i, code in enumerate(["36", "06"])])
    national = tmp/"states.csv"
    national.write_text("SUMLEV,STATE,CENSUS2010POP,POPESTIMATE2019\n"
                        "010,00,308745538,1\n040,01,4779736,1\n"
                        "040,06,37253956,1\n040,36,19378102,1\n", encoding="ascii")
    digest = census_table.filehash(national, check)
    if os.environ.get("US_CENSUS_2010"):
        national = Path(os.environ["US_CENSUS_2010"])
        digest = census_table.US_TABLE
    with patch.object(census_table, "US_TABLE", digest):
        out = run("states", AREAS=str(us), CENSUS=str(national), REGION_KEY="STATEFP",
                  COUNT="", POPULATION="", METRIC=1)
        state_map = QgsVectorLayer(out["GPKG"], "states", "ogr")
        assert {f["STATEFP"]: f["census_total"] for f in state_map.getFeatures()} == {
            "06": 37253956, "36": 19378102}
        assert json.loads(Path(out["JSON"]).read_text())["census"]["year"] == 2010
        del state_map
    print("US state census passed", digest, flush=True)
    import count_grids
    count_grids.verify(tmp)
    import sys
    count_grids.sources(tmp, bool(os.environ.get("POP_LIVE")) or "--world" in sys.argv)
    import cloud
    cloud.verify(tmp)
    cloud.verify_drive(tmp)
    if os.environ.get("GHSL_TEST_DIR"):
        count_grids.real_tiles(tmp, Path(os.environ["GHSL_TEST_DIR"]))
    if "--world" in sys.argv:
        if not os.environ.get("GHSL_TEST_DIR"):
            count_grids.live_sample(tmp)
        from worldpop_test import world
        world(tmp)
        from selection6 import national
        national(tmp)
        from selection6 import expanded
        expanded(tmp)
        from selection6 import extended
        extended(tmp)
        from resilience74 import verify as verify_recovery
        verify_recovery(tmp)
        from monitor75 import verify as verify_monitor
        verify_monitor(tmp)
        from health82 import tables, recovery
        tables(tmp)
        recovery()
        from access821 import acceptance
        acceptance(tmp)
    registry.removeProvider(provider)
    print("4C.4 passed: five metrics, rates, NULL, zeros, thresholds, spatial assignment and protections")


try:
    with TemporaryDirectory() as temp:
        verify(Path(temp))
finally:
    gc.collect()
    from qgis.PyQt.QtCore import QCoreApplication, QEvent
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    app.exitQgis()
    print("exitQgis returned", flush=True)
