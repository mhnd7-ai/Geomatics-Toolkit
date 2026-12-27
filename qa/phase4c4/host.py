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

    for metric in range(5):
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
        for index in (2, 3, 4):
            assert QgsVariantUtils.isNull(features[index]["svc_10k"])
        del layer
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
