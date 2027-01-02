"""Natural Earth 1:10m, simplified regional fixtures. Test features are synthetic."""

import json
from pathlib import Path

import processing
from qgis.core import QgsProcessingException


def exercise(root):
    def layer(name, kind, coords):
        path = root / (name + ".geojson")
        path.write_text(
            json.dumps(
                {
                    "type": "FeatureCollection",
                    "features": [
                        {
                            "type": "Feature",
                            "properties": {},
                            "geometry": {"type": kind, "coordinates": c},
                        }
                        for c in coords
                    ],
                }
            )
        )
        return str(path)

    point = layer("stations", "Point", [[29.92, 31.2], [0, 0]])
    line = layer("roads", "LineString", [[[28, 31.16], [32, 31.16]]])
    fixtures = Path(__file__).with_name("areas827h.geojson")
    options = {"AREAS": str(fixtures), "KEY": "name_en", "LAYERS": [point, line]}

    def run(folder, **kw):
        result = processing.run(
            "surveytools:area_service_report",
            dict(options, OUTPUT=str(root / folder), **kw),
        )
        assert Path(result["PDF"]).read_bytes().startswith(b"%PDF")
        return json.loads(Path(result["JSON"]).read_bytes())["areas"]

    pages = run("all827h")
    assert len(pages) == 10 and all(a["km2"] > 0 for a in pages)
    assert {
        "Alexandria",
        "California",
        "São Paulo",
        "Tokyo",
        "Berlin",
        "New South Wales",
    } <= {a["area"] for a in pages}
    (focus,) = run(
        "one827h",
        POINT="29.92,31.20 [EPSG:4326]",
        ISO="EGY",
        LEVEL="governorate",
        MATRIX=str(
            fixtures.resolve().parents[2] / "docs/phase4/coverage826b/matrix.csv"
        ),
    )
    assert focus["area"] == "Alexandria" and focus["layers"][0]["records"] == 1
    assert 0 < focus["layers"][1]["km"] < 300
    assert any(
        r["indicator"] == "hospitals" and r["value"] == "137"
        for r in focus["observations"]
    )
    try:
        run("empty827h", POINT="0,0 [EPSG:4326]")
    except QgsProcessingException:
        assert not (root / "empty827h").exists()
    else:
        raise AssertionError("Unexpected match for offshore location")
    print(
        "F8.2.7-H atlas passed", len(pages), focus["area"], focus["layers"], flush=True
    )
