"""Build real 4B outputs from controlled fixtures in a clean profile."""
import json
from qgis.core import (QgsGeometry, QgsRectangle, QgsProcessingContext,
                       QgsProcessingFeedback, QgsProcessingException)
from survey_tools.globe_data import record
from survey_tools.globe_window import Dialog
from survey_tools.globe_prepare import prepare
from survey_tools.thematic import plan
from survey_tools.thematic_algorithm import ThematicPlan
from survey_tools.geo_store import GeoError


def check(*args):
    pass


def options(root):
    d = Dialog(None, False, root / "cache")
    try:
        return d.cache(), dict(d.options(), conditions=[], source="coverage",
                               epsg=4326, atlas=False, geometry=0, duplicates=False)
    finally:
        d.close()
        d.dispose()
        d.deleteLater()


def reject(fn):
    try:
        fn()
    except (GeoError, QgsProcessingException):
        return
    raise AssertionError("Expected rejection")


def verify(tmp):
    cache, opts = options(tmp)
    rows = [record(QgsGeometry.fromRect(QgsRectangle(i, 0, i+1, 1)),
                   "local", "TEST", 1, "v", str(i), "Unit " + str(i)) for i in (0, 1)]
    root = tmp / "areas"
    prepare(cache, check, check, rows, opts, root)
    p = root / "coverage/data.gpkg"
    assert plan(p)["selected"] == "boundaries"
    assert plan(p, "label", "category")["selected"] == "categorized"
    reject(lambda: plan(p, "population", "count"))
    reject(lambda: plan(p, "label", "density"))
    reject(lambda: plan(p, "unknown", "count"))
    reject(lambda: plan(p, method="points"))
    alg = ThematicPlan()
    alg.initAlgorithm()
    ctx = QgsProcessingContext()
    feedback = QgsProcessingFeedback()
    output = tmp / "plan.json"
    args = dict(SOURCE=str(p), OUTPUT=str(output), ROLE=1, FIELD="label", METHOD=0)
    alg.processAlgorithm(args, ctx, feedback)
    assert json.loads(output.read_bytes())["selected"] == "categorized"
    reject(lambda: alg.processAlgorithm(args, ctx, feedback))
    feedback.cancel()
    reject(lambda: alg.processAlgorithm(args, ctx, feedback))
    for kind, coords, expected in (
        ("Point", lambda x: [x, .5], "points"),
        ("LineString", lambda x: [[x, .2], [x, .8]], "linear"),
        ("Polygon", lambda x: [[[x,.2],[x,.6],[x+.1,.6],[x+.1,.2],[x,.2]]], "boundaries"),
    ):
        src = tmp / (kind + ".geojson")
        src.write_text(json.dumps(dict(type="FeatureCollection", features=[
            dict(type="Feature", properties=dict(amount=i, ratio=i/10),
                 geometry=dict(type=kind, coordinates=coords(i+.2))) for i in (0,1)])))
        prepare(cache, check, check, rows, dict(opts, source="local", input=str(src)), tmp / kind)
        path = tmp / kind / "features/data.gpkg"
        assert plan(path)["selected"] == expected
        assert plan(path, "amount", "count", "graduated")["selected"] == "graduated"
        reject(lambda: plan(path, "amount", "count", "choropleth"))
        if kind == "Polygon":
            assert plan(path, "ratio", "density")["selected"] == "choropleth"
            assert plan(path, "amount", "count")["selected"] == "proportional"
    selection = root / "selection.json"
    doc = json.loads(selection.read_bytes())
    doc["regions"][0]["candidate"] = True
    selection.write_text(json.dumps(doc))
    reject(lambda: plan(p))
    doc["regions"][0]["candidate"] = False
    selection.write_text(json.dumps(doc))
    with p.open("ab") as out:
        out.write(b"changed")
    reject(lambda: plan(p))
    print("4C.1 vector, selection, output protection and cancellation passed")
    from osgeo import gdal, osr
    tif = tmp / "climate.tif"
    ds = gdal.GetDriverByName("GTiff").Create(str(tif), 20, 10, 1, gdal.GDT_Float32)
    ref = osr.SpatialReference()
    ref.ImportFromEPSG(4326)
    ds.SetProjection(ref.ExportToWkt())
    ds.SetGeoTransform((0, .1, 0, 1, 0, -.1))
    ds.GetRasterBand(1).Fill(15)
    ds = None
    prepare(cache, check, check, rows, dict(opts, source="climate", input=str(tif),
            variable="temperature", units="C", period="2020"), tmp / "grid")
    grid = tmp / "grid/raster/data.tif"
    report = plan(grid)
    assert report["selected"] == "raster" and report["audit"]["bands"][0]["valid"] == 200
    reject(lambda: plan(grid, method="terrain"))
    print("4C.1 raster passed")
