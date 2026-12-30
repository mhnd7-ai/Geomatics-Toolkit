"""Public-domain Natural Earth 5.1.1 geometry fixtures. Keep separate from statistical scopes."""

import gzip
import hashlib
import json
import sys
from pathlib import Path

from osgeo import ogr

SOURCE = "https://naturalearth.s3.amazonaws.com/10m_cultural/ne_10m_admin_1_states_provinces.zip"
PIN = "efc59726337323058f9446210adc96673179cd344e053666ee3d28cb58ba2b05"
SAMPLES = [
    "EGY",
    "SAU",
    "ARE",
    "JOR",
    "BHR",
    "QAT",
    "OMN",
    "NGA",
    "ZAF",
    "KEN",
    "CHN",
    "IND",
    "IDN",
    "BGD",
    "THA",
    "JPN",
    "SWE",
    "DEU",
    "FRA",
    "GBR",
    "USA",
    "CAN",
    "BRA",
    "ARG",
    "AUS",
    "NZL",
]
FILE = (
    Path(__file__).resolve().parents[2] / "docs/phase4/coverage826b/regions.geojson.gz"
)


def build(archive):
    assert hashlib.sha256(archive.read_bytes()).hexdigest() == PIN
    source = ogr.Open("/vsizip/" + archive.resolve().as_posix())
    selected = set()
    features = []
    for feature in source.GetLayer(0):
        iso = feature["adm0_a3"]
        if iso not in SAMPLES or (iso != "EGY" and iso in selected):
            continue
        geometry = feature.GetGeometryRef()
        assert geometry.IsValid()
        selected.add(iso)
        features.append(
            {
                "type": "Feature",
                "properties": {
                    "iso": iso,
                    "name": feature["name"],
                    "code": feature["adm1_code"],
                },
                "geometry": json.loads(geometry.ExportToJson()),
            }
        )
    assert selected == set(SAMPLES)
    raw = json.dumps(
        {"type": "FeatureCollection", "features": features}, ensure_ascii=False
    ).encode()
    FILE.write_bytes(gzip.compress(raw, mtime=0))


def verify():
    from qgis.core import QgsGeometry
    from qgis.PyQt.QtCore import QByteArray

    features = json.loads(gzip.decompress(FILE.read_bytes()))["features"]
    codes = set()
    countries = set()
    for item in features:
        props = item["properties"]
        geometry = QgsGeometry()
        geometry.fromWkb(
            QByteArray(
                bytes(
                    ogr.CreateGeometryFromJson(
                        json.dumps(item["geometry"])
                    ).ExportToWkb()
                )
            )
        )
        assert not geometry.isEmpty() and geometry.isGeosValid() and geometry.area() > 0
        assert geometry.contains(geometry.pointOnSurface())
        assert props["code"] and props["code"] not in codes
        codes.add(props["code"])
        countries.add(props["iso"])
    assert countries == set(SAMPLES)
    egypt = [
        f["properties"]["name"] for f in features if f["properties"]["iso"] == "EGY"
    ]
    assert len(egypt) == 27 and "Al Iskandariyah" in egypt
    print("GEOMETRY", len(features), len(countries), len(egypt), flush=True)


if __name__ == "__main__":
    build(Path(sys.argv[1]))
