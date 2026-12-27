"""Real boundaries when supplied, always synthetic attributes."""
import json
from qgis.core import QgsGeometry, QgsRectangle, QgsProcessingContext, QgsProcessingFeedback, QgsProcessingException
from qgis.PyQt.QtGui import QColor
from survey_tools.globe_data import record, geom
from survey_tools.globe_prepare import prepare
from survey_tools.thematic_render import render
from survey_tools.thematic_style_algorithm import ThematicStyle
from survey_tools.choropleth import RAMPS
from survey_tools.classification import METHODS
from survey_tools.geo_store import GeoError
from checks import check, options, pixels


def test_fills(tmp, regions=None):
    cache, opts = options(tmp)
    cache.offline = True
    if regions:
        shapes = [geom(r) for r in regions]
        rows = regions
        values = [-3, -2, -1, 1, 2, 3]
    else:
        shapes = [QgsGeometry.fromRect(QgsRectangle(i%4, i//4, i%4+1, i//4+1)) for i in range(8)]
        rows = [record(QgsGeometry.fromRect(QgsRectangle(0, 0, 4, 2)), "local", "TEST", 1, "v", "1", "Test")]
        values = [-3, -2, -1, 0, 1, 2, 3, None]
    src = tmp / "values.geojson"
    src.write_text(json.dumps(dict(type="FeatureCollection", features=[
        dict(type="Feature", properties=dict(amount=v*v if v is not None else None, rate=v, base=100, bad=0, share=abs(v) if v is not None else None),
             geometry=json.loads(g.asJson(17))) for v, g in zip(values, shapes)])))
    prepare(cache, check, check, rows, dict(opts, source="local", input=str(src)), tmp / "data")
    source = tmp / "data/features/data.gpkg"
    for rejected in ("rate", "bad"):
        try:
            render(source, tmp/"invalid-count", rejected, proportional=True)
        except GeoError:
            assert not (tmp/"invalid-count").exists()
        else:
            raise AssertionError(rejected)
    circles = tmp / "circles"
    mapped = render(source, circles, "amount", proportional=True, size=12)
    assert mapped["selected"] == "proportional"
    assert [e["count"] for e in mapped["legend"]] == ([6, 0, 0] if regions else [6, 1, 1])
    if not regions:
        inks = pixels(circles)
        assert all(QColor(e["color"]).rgb() in inks for e in mapped["legend"])
    print("4C.3-C polygon circles", len(values), flush=True)
    cfg = dict(role="rate", unit="change per 100", signed=True, denominator="base",
               credit="Synthetic values / " + ("Natural Earth" if regions else "test rectangles"),
               palette="Blue-Orange", zero="#ffee00")
    for i, name in enumerate(["Blue-Orange"] if regions else RAMPS):
        dest = tmp / name
        method = METHODS[i % 6]
        opts = dict(method=method, classes=4)
        if method == "manual":
            opts["breaks"] = [-1, 0, 1]
        result = render(source, dest, "rate", classification=opts,
                        choropleth=dict(cfg, palette=name, reverse=bool(i%2)))
        assert sum(x["count"] for x in result["legend"]) == len(values)
        assert len(result["hashes"]) >= 5
        if regions:
            print("WORLD choropleth", [r["name"] for r in rows], flush=True)
            return
        assert [x["count"] for x in result["legend"][-2:]] == [1, 1]
        inks = pixels(dest)
        assert all(QColor(x["color"]).rgb() in inks for x in result["legend"] if x["count"])
    for patch in (dict(role="count"), dict(role="density"), dict(denominator="bad"),
                  dict(unit=""), dict(midpoint=5), dict(colors=["bad", "ink"]),
                  dict(role="percentage", signed=False, scale=1), dict(signed=False)):
        try:
            render(source, tmp / "fail", "share" if "scale" in patch else "rate",
                   classification={}, choropleth=dict(cfg, **patch))
        except GeoError:
            assert not (tmp / "fail").exists()
        else:
            raise AssertionError(patch)
    alg = ThematicStyle()
    alg.initAlgorithm()
    settings = dict(role="percentage", denominator=100, unit="%", scale=100, credit="fixture",
                    colors=["#ffffff", "#221166"], opacity=.8, width=0, auto_classes=True)
    args = dict(SOURCE=str(source), FIELD="share", OUTPUT=str(tmp/"pct"),
                CLASSIFICATION=1, CHOROPLETH=json.dumps(settings))
    alg.processAlgorithm(args, QgsProcessingContext(), QgsProcessingFeedback())
    assert (tmp/"pct/style.qml").is_file()
    # One interior break must produce two classes regardless of the UI count.
    for auto in (True, False):
        dest = tmp / f"manual-{auto}"
        manual = dict(args, CLASSIFICATION=6, CLASSES=5, BREAKS="1",
                      OUTPUT=str(dest), CHOROPLETH=json.dumps(dict(settings, auto_classes=auto)))
        alg.processAlgorithm(manual, QgsProcessingContext(), QgsProcessingFeedback())
        info = json.loads((dest / "classification.json").read_bytes())
        assert info["boundaries"] == [0, 1, 3] and info["counts"] == [3, 4]
    for cuts in ("1,1", "2,1", "4"):
        try:
            alg.processAlgorithm(dict(manual, BREAKS=cuts, OUTPUT=str(tmp/"invalid-cuts")),
                                 QgsProcessingContext(), QgsProcessingFeedback())
        except QgsProcessingException:
            assert not (tmp/"invalid-cuts").exists()
        else:
            raise AssertionError(cuts)

    def cancel():
        raise GeoError("Cancelled")

    for folder, check_fn in (("pct", check), ("cancel", cancel)):
        try:
            render(source, tmp/folder, "rate", classification={}, choropleth=cfg, check=check_fn)
        except GeoError:
            assert (tmp/"pct/style.qml").is_file() and not (tmp/"cancel").exists()
        else:
            raise AssertionError(folder)
    print("4C.3-B1/B2 10 ramps, 6 methods, Processing, PNG, QML and invalid inputs passed", flush=True)
