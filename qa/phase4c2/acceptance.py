"""4C.3-E paired tests on six real boundaries per level with synthetic values."""
import hashlib
import json
import os
import time
from pathlib import Path
from shutil import copyfile

from qgis.core import Qgis, QgsVectorLayer
from qgis.PyQt.QtGui import QImage, QColor
from survey_tools.classification import METHODS
from survey_tools.globe_prepare import prepare
from survey_tools.thematic_render import render
from checks import check, options


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def validate(base, regions, level, codes, archive_hash):
    root = base / "acceptance"
    root.mkdir()
    cache, opts = options(root)
    cache.offline = True
    polygons = base / "data/features/data.gpkg"
    layer = QgsVectorLayer(str(polygons), "polygons", "ogr")
    assert layer.isValid() and layer.featureCount() == 6
    features = []
    for feature in layer.getFeatures():
        geometry = feature.geometry()
        point = geometry.pointOnSurface()
        assert geometry.contains(point)
        features.append(dict(type="Feature", geometry=json.loads(point.asJson(17)),
                             properties=dict(rate=feature["rate"], amount=feature["amount"])))
    del layer
    values = sorted(f["properties"]["rate"] for f in features)
    assert values == [-3, -2, -1, 1, 2, 3]
    src = root / "points.geojson"
    src.write_text(json.dumps(dict(type="FeatureCollection", features=features)))
    prepare(cache, check, check, regions, dict(opts, source="local", input=str(src)), root / "prepared")
    points = root / "prepared/features/data.gpkg"
    hashes = {p: digest(p) for p in (points, polygons)}
    evidence = Path(os.environ.get("ACCEPTANCE_DIR", str(root / "evidence"))) / level
    evidence.mkdir(parents=True)
    runs = {}
    credit = "Natural Earth boundaries, synthetic values / قيم تجريبية"

    def run(path, tag, field, **kwargs):
        dest = root / tag
        start = time.monotonic()
        render(path, dest, field, **kwargs)
        elapsed = time.monotonic() - start
        data = json.loads((dest / "map.json").read_text(encoding="utf8"))
        assert data["sha256"] == hashes[path] and data["audit"]["count"] == 6
        assert sum(e["count"] for e in data["legend"]) == 6
        for filename, stamp in data.get("hashes", {}).items():
            assert digest(dest / filename) == stamp
        image = QImage(str(dest / "preview.png"))
        assert (image.width(), image.height()) == (1400, 1000)
        colors = {QColor(e["color"]).rgb() for e in data["legend"] if e["count"]}
        assert any(image.pixel(x, y) in colors for y in range(0, 1000, 2)
                   for x in range(0, 1400, 2)), tag
        fresh = QgsVectorLayer(str(path), "reload", "ogr")
        message, ok = fresh.loadNamedStyle(str(dest / "style.qml"))
        assert ok and fresh.isValid(), message
        assert fresh.renderer().type() == ("graduatedSymbol" if tag.startswith("graduated") else "categorizedSymbol")
        del fresh
        for item in dest.iterdir():
            if item.suffix in (".png", ".qml", ".json"):
                copyfile(item, evidence / (tag + "-" + item.name))
        runs[tag] = dict(seconds=round(elapsed, 4), counts=[e["count"] for e in data["legend"]],
                         preview_sha256=digest(dest / "preview.png"))
        return data

    for method in METHODS:
        config = dict(method=method, classes=3)
        if method == "manual":
            config["breaks"] = [-2, 1]
        fill = run(polygons, "fill-" + method, "rate", classification=config,
                   choropleth=dict(role="rate", signed=True, denominator=100, unit="per 100",
                                   credit=credit, palette="Blue-Orange"))
        dots = run(points, "graduated-" + method, "rate", classification=config)
        for key in ("counts", "boundaries", "method", "valid", "missing"):
            assert fill["classification"][key] == dots["classification"][key], (method, key)
        cuts = fill["classification"]["boundaries"]
        expected = [sum((v >= lo if i == 0 else v > lo) and v <= hi for v in values)
                    for i, (lo, hi) in enumerate(zip(cuts, cuts[1:]))]
        assert expected == dots["classification"]["counts"] == runs["fill-" + method]["counts"][:-1]
        if method == "manual":
            assert expected == [2, 2, 2]
    for path, tag in [(points, "counts-points"), (polygons, "counts-polygons")]:
        result = run(path, tag, "amount", proportional=True, reference_maximum=16, size=12)
        assert result["scale"]["maximum"] == 16 and runs[tag]["counts"] == [6, 0, 0]
        assert not QImage(str(evidence / (tag + "-legend.png"))).isNull()
    assert all(digest(p) == stamp for p, stamp in hashes.items())
    assert len(runs) == 14
    summary = dict(version=Qgis.QGIS_VERSION, credit=credit, level=level, codes=sorted(codes),
                   archive_sha256=archive_hash, runs=runs)
    (evidence / "results.json").write_text(json.dumps(summary, indent=2))
    print("4C.3-E", level, sorted(codes), len(runs), "maps passed", Qgis.QGIS_VERSION, flush=True)
