"""Render real GPKGs from controlled geometries. Check pixels and style reload."""
import json
from pathlib import Path
from qgis.core import QgsGeometry, QgsRectangle, QgsProcessingContext, QgsProcessingFeedback
from qgis.PyQt.QtGui import QImage, QColor
from survey_tools.geo_import import vector
from survey_tools.globe_data import record
from survey_tools.globe_prepare import prepare
from survey_tools.thematic_render import render
from survey_tools.thematic_style_algorithm import ThematicStyle
from survey_tools.globe_window import Dialog
from survey_tools.geo_store import GeoError


def check(*args):
    pass


def options(tmp):
    d = Dialog(None, False, tmp / "cache")
    try:
        return d.cache(), dict(d.options(), conditions=[], epsg=4326, atlas=False,
                               geometry=0, duplicates=False, dissolve=False)
    finally:
        d.close()
        d.dispose()
        d.deleteLater()


def pixels(dest):
    img = QImage(str(dest / "preview.png"))
    assert (img.width(), img.height()) == (1400, 1000)
    return {img.pixel(x, y) for x in range(1400) for y in range(0, 1000, 3)}


def verify(tmp):
    cache, opts = options(tmp)
    rows = [record(QgsGeometry.fromRect(QgsRectangle(0, 0, 3, 1)),
                   "local", "TEST", 1, "v", "1", "Test")]
    for kind, coords in (
        ("Point", lambda x: [x, .5]),
        ("LineString", lambda x: [[x, .2], [x, .8]]),
        ("Polygon", lambda x: [[[x,.2],[x,.6],[x+.3,.6],[x+.3,.2],[x,.2]]]),
    ):
        src = tmp / (kind + ".geojson")
        src.write_text(json.dumps(dict(type="FeatureCollection", features=[
            dict(type="Feature", properties=dict(service=value, amount=[1,4,9][i]),
                 geometry=dict(type=kind, coordinates=coords(i+.3)))
            for i, value in enumerate(["مدرسة", "Hospital", None])])))
        prepare(cache, check, check, rows, dict(opts, source="local", input=str(src)), tmp / kind)
        path = tmp / kind / "features/data.gpkg"
        dest = tmp / (kind + "-map")
        result = render(path, dest, "service", 1, "diamond", 5)
        assert [i["count"] for i in result["legend"]] == [1, 1, 1]
        colors = pixels(dest)
        for item in result["legend"]:
            assert QColor(item["color"]).rgb() in colors, (kind, item)
        layer = vector(path, {}, check)
        message, ok = layer.loadNamedStyle(str(dest / "style.qml"))
        assert ok and layer.renderer().type() == "categorizedSymbol", message
        assert len(layer.renderer().categories()) == 3
        del layer
        print("STYLE", kind, "passed")
        if kind == "Point":
            alg = ThematicStyle()
            alg.initAlgorithm()
            target = tmp / "point-circles"
            alg.processAlgorithm(dict(SOURCE=str(path), OUTPUT=str(target), FIELD="amount",
                                      PROPORTIONAL=True, SIZE=12), QgsProcessingContext(), QgsProcessingFeedback())
            img = QImage(str(target / "preview.png"))
            blue = QColor("#2166ac").rgb()
            areas = [sum(img.pixel(x,y) == blue for x in range(i*1400//3,(i+1)*1400//3)
                         for y in range(460,540)) for i in range(3)]
            print("4C.3-C rendered point areas", areas, flush=True)
            assert areas[0] and 3.5 < areas[1]/areas[0] < 4.8 and 8 < areas[2]/areas[0] < 11
            out = tmp / "simple"
            res = alg.processAlgorithm(dict(SOURCE=str(path), OUTPUT=str(out), SHAPE=1,
                                            SIZE=4, PALETTE=0), QgsProcessingContext(), QgsProcessingFeedback())
            assert Path(res["QML"]).is_file() and QColor("#0072b2").rgb() in pixels(out)
            assert json.loads(Path(res["JSON"]).read_bytes())["selected"] == "points"
            for target, field in [(out, ""), (tmp / "bad", "unknown")]:
                try:
                    render(path, target, field)
                except GeoError:
                    pass
                else:
                    raise AssertionError("Expected refusal")
            assert not (tmp / "bad").exists()
            def stop():
                raise InterruptedError
            try:
                render(path, tmp / "stopped", check=stop)
            except InterruptedError:
                assert not (tmp / "stopped").exists()
            else:
                raise AssertionError("Cancellation ignored")
