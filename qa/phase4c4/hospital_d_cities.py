"""Bounded real HOT samples around Natural Earth points, not municipal statistics."""

import json
import re
import sys
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

from osgeo import ogr
from qgis.core import QgsApplication, QgsDistanceArea, QgsPointXY

from survey_tools.facility_sources import hot_url, osm_sites

TARGETS = {
    "EGY": ["Alexandria", "Cairo"],
    "JPN": ["Tokyo"],
    "DEU": ["Berlin"],
    "MEX": ["Mexico City"],
    "BRA": ["São Paulo"],
    "AUS": ["Sydney"],
}


def sample(folder):
    archive = folder / "cities.zip"
    assert (
        sha256(archive.read_bytes()).hexdigest()
        == "2963ee08f7743f13f37d5243acd77a2f7a510e26a36c7e04b920f1b381f2b251"
    )
    ds = ogr.Open("/vsizip/" + archive.as_posix())
    cities = {
        (f["adm0_a3"], f["name"]): (f["longitude"], f["latitude"])
        for f in ds.GetLayer()
        if f["name"] in TARGETS.get(f["adm0_a3"], [])
    }
    d = QgsDistanceArea()
    assert d.setEllipsoid("WGS84")
    for iso, names in TARGETS.items():
        path = folder / (iso + ".zip")
        with ZipFile(path) as z:
            info = z.read("README.txt").decode()
            assert "ODC-ODbL" in info
        date = re.search(r"Snapshot:\s+(\d{4}-\d{2}-\d{2})", info)[1]
        rows = [
            r
            for r in osm_sites(path, iso, False, lambda: None)
            if r["category"] == "hospital"
        ]
        for name in names:
            center = cities[iso, name]
            hits = {
                r["uid"]
                for r in rows
                if d.measureLine(QgsPointXY(*center), QgsPointXY(r["lon"], r["lat"]))
                <= 10000
            }
            yield {
                "iso": iso,
                "city": name,
                "lonlat": center,
                "mapped_ids_10km": len(hits),
                "source": hot_url(iso),
                "date": date,
                "sha256": sha256(path.read_bytes()).hexdigest(),
                "license": "© OpenStreetMap contributors, ODbL 1.0",
            }


if __name__ == "__main__":
    QgsApplication.setPrefixPath("/usr", True)
    app = QgsApplication([], False)
    app.initQgis()
    try:
        print(
            json.dumps(
                list(sample(Path(sys.argv[1]).absolute())), ensure_ascii=False, indent=2
            )
        )
    finally:
        app.exitQgis()
