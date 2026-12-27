"""Native classification, staged QML and Processing regression probes."""

import math
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from qgis.core import Qgis, QgsApplication, QgsFeature, QgsMarkerSymbol, QgsVectorLayer
from qgis.PyQt.QtGui import QColor

app = QgsApplication([], True)
app.initQgis()


def run(tmp):
    from survey_tools.classification import METHODS
    from survey_tools.geo_store import GeoError
    from survey_tools.thematic_classes import graduated, reload_verified, verify

    def check():
        pass

    def marker(i, n):
        return QgsMarkerSymbol.createSimple(
            {"color": QColor.fromHsv(20 * i, 180, 170).name()}
        )

    def probe(tag, values, method="manual", k=3, breaks=None, kind="double"):
        layer = QgsVectorLayer("Point?crs=EPSG:4326&field=score:" + kind, tag, "memory")
        assert layer.isValid()
        fs = []
        for v in [*values, None]:
            f = QgsFeature(layer.fields())
            f.setAttributes([v])
            fs.append(f)
        assert layer.dataProvider().addFeatures(fs)[0]
        assert [f[0] for f in layer.getFeatures()][:-1] == values
        fit, legend, info = graduated(
            layer,
            "score",
            {"method": method, "classes": k, "breaks": breaks, "precision": 0},
            marker,
            check,
        )
        path = tmp / (tag + ".qml")
        msg, ok = layer.saveNamedStyle(str(path))
        assert ok, msg
        reload_verified(layer, path, "score", fit, check)
        assert [x.label() for x in layer.renderer().ranges()] == [
            x["label"] for x in legend
        ]
        assert fit.missing == 1 and fit.valid == len(values)
        print(tag, fit.counts, fit.status, info["integer_expression"], flush=True)
        if tag == "adjacent":
            # Force the zero cut to include the positive neighbour.
            layer.renderer().updateRangeUpperValue(0, 0.25)
            try:
                verify(layer, "score", fit, check)
            except GeoError as exc:
                assert "class mismatch" in str(exc)
            else:
                raise AssertionError("Shifted native range was not rejected")
        if fit.approximate:
            assert all("Approximate Jenks" in x["label"] for x in legend)
        return fit, legend, info

    data = [
        -1,
        math.nextafter(0, -1),
        0,
        math.nextafter(0, 1),
        math.nextafter(1, 0),
        1,
        math.nextafter(1, 2),
        2,
    ]
    assert probe("adjacent", data, breaks=[0, 1])[0].counts == (3, 3, 2)
    for method in METHODS[:-1]:
        probe(method, list(range(10)), method, 5)
    assert probe("singleton", [0] * 4, "equal_interval")[0].effective_classes == 1
    assert probe("tied", [0, 0, 0, 1, 2], "quantile", 2)[0].counts == (3, 2)
    assert probe("empty", [0, 1], breaks=[0.0001, 0.0002])[1][1]["empty"]
    assert probe("tiny", [0, 1e-20, 2e-20, 3e-20], breaks=[1e-20, 2e-20])[0].counts == (
        2,
        1,
        1,
    )
    assert probe("approx", list(range(513)), "jenks")[2]["approximate"]
    assert probe(
        "signed",
        [-(2**63), -(2**53), -1, 0, 1, 2**53, 2**63 - 1],
        breaks=[-1, 0],
        kind="long",
    )[0].counts == (3, 1, 3)
    for i, base in enumerate([2**53, 2**62, -(2**62), 2**63 - 5, -(2**63)]):
        vals = [base + j for j in range(5)]
        assert probe("int" + str(i), vals, breaks=[base + 1, base + 2], kind="long")[
            0
        ].counts == (2, 1, 2)


def output(tmp):
    import json

    from qgis.core import (
        QgsGeometry,
        QgsProcessingContext,
        QgsProcessingFeedback,
        QgsRectangle,
    )

    from survey_tools.globe_data import record
    from survey_tools.globe_prepare import prepare
    from survey_tools.thematic_style_algorithm import ThematicStyle

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "phase4c2"))
    from checks import check, options, pixels

    cache, opts = options(tmp)
    rows = [
        record(
            QgsGeometry.fromRect(QgsRectangle(0, 0, 10, 1)),
            "local",
            "TEST",
            1,
            "v",
            "1",
            "Test",
        )
    ]
    alg = ThematicStyle()
    alg.initAlgorithm()
    for tag, values, limits in [
        ("decimal", [0.0001, 0.0002, 0.0003, 0.0004, None], "0.0002,0.0003"),
        ("wide", [2**62 + i for i in range(4)], f"{2**62 + 1}.0,{2**62 + 2}"),
        ("constant", [7, 7, 7], ""),
    ]:
        src = tmp / (tag + ".geojson")
        src.write_text(
            json.dumps(
                {
                    "type": "FeatureCollection",
                    "features": [
                        {
                            "type": "Feature",
                            "properties": {"score": v},
                            "geometry": {
                                "type": "Point",
                                "coordinates": [i + 0.5, 0.5],
                            },
                        }
                        for i, v in enumerate(values)
                    ],
                }
            )
        )
        prepare(
            cache,
            check,
            check,
            rows,
            dict(opts, source="local", input=str(src)),
            tmp / tag,
        )
        path = tmp / tag / "features/data.gpkg"
        dest = tmp / (tag + "-out")
        feedback = QgsProcessingFeedback()
        alg.processAlgorithm(
            {
                "SOURCE": str(path),
                "FIELD": "score",
                "OUTPUT": str(dest),
                "CLASSIFICATION": 6 if limits else 1,
                "CLASSES": 3,
                "BREAKS": limits,
                "PRECISION": 0,
            },
            QgsProcessingContext(),
            feedback,
        )
        meta = json.loads((dest / "map.json").read_text())
        info = meta["classification"]
        assert info["counts"] == ([2, 1, 1] if limits else [3]), info
        if tag == "wide":
            assert info["integer_expression"] and info["boundaries"][1] == 2**62 + 1
        if tag == "constant":
            assert "one effective class" in str(meta["warnings"])
        if tag == "decimal":
            assert info["missing"] == 1 and info["precision"] >= 4
        actual = pixels(dest)
        assert all(QColor(item["color"]).rgb() in actual for item in meta["legend"])
        print(tag, info["counts"], "Processing/PNG/QML/JSON passed", flush=True)


try:
    with TemporaryDirectory() as tmp:
        run(Path(tmp))
        output(Path(tmp))
finally:
    app.exitQgis()
print("4C.3-B passed", Qgis.QGIS_VERSION)
