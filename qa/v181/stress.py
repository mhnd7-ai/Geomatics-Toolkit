"""Measure a synthetic interruption, atlas and PDF on the worker provider."""

import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

sys.path[:0] = [".", "/usr/share/qgis/python/plugins"]
from qgis.core import QgsApplication, QgsProcessingContext, QgsProcessingFeedback
from processing.core.Processing import Processing
from survey_tools.batch import run_batch
from survey_tools.automation import Host, crs_check
from survey_tools.workflow import save_workflow
from survey_tools.presets import preset

app = QgsApplication([], False)
app.setPrefixPath("/usr", True)
app.initQgis()
Processing.initialize()

from survey_tools.monitor import estimate
import statistics

opts = dict(
    registry=Host(QgsProcessingContext(), QgsProcessingFeedback()).registry(),
    crs_check=crs_check,
)
from osgeo import ogr, osr
import csv


def create_fixture(file, n, kind):
    ref = osr.SpatialReference()
    ref.ImportFromEPSG(32635)
    db = ogr.GetDriverByName("GPKG").CreateDataSource(str(file))

    def add(layer, wkt, i):
        f = ogr.Feature(layer.GetLayerDefn())
        f.SetGeometry(ogr.CreateGeometryFromWkt(wkt))
        if layer.GetName() == "neighborhoods":
            f.SetField("district", str(i))
            f.SetField("population", 10000)
        assert layer.CreateFeature(f) == 0

    poly = db.CreateLayer(
        "neighborhoods" if kind == "B" else "parcel", ref, ogr.wkbPolygon
    )
    if kind == "B":
        poly.CreateField(ogr.FieldDefn("district", ogr.OFTString))
        poly.CreateField(ogr.FieldDefn("population", ogr.OFTInteger))
    poly.StartTransaction()
    for i in range(4 if kind == "B" else n):
        w = 1000 if kind == "B" else 10
        x = 500000 + i * w
        y = 3000000
        add(
            poly,
            f"POLYGON(({x} {y},{x + w} {y},{x + w} {y + w},{x} {y + w},{x} {y}))",
            i,
        )
    poly.CommitTransaction()
    if kind == "B":
        pts = db.CreateLayer("schools", ref, ogr.wkbPoint)
        pts.StartTransaction()
        for i in range(n):
            add(
                pts,
                f"POINT ({500001 + (i % 4) * 1000 + (i // 4) % 100} {3000001 + i // 400})",
                i,
            )
        pts.CommitTransaction()
        pts = None
    poly = db = None


for n in (1000, 10000):
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        for name in ("survey_points.csv", "revisit_points.csv"):
            with (root / name).open("w") as f:
                print("point_number,easting,northing,elevation,description", file=f)
                for i in range(n):
                    print(
                        f"{i + 1},777000.{i:05},3456000,{-0.25 if name.startswith('survey') else -0.20},sample",
                        file=f,
                    )
        for kind in "ABCD":
            if kind in "BC":
                create_fixture(
                    root
                    / (
                        "qgis_field_practice.gpkg"
                        if kind == "C"
                        else "neighborhood_services.gpkg"
                    ),
                    n,
                    kind,
                )
            path = root / (kind + ".json")
            save_workflow(preset(kind, organized=True, spreadsheet=True), path, **opts)
            dest = root / kind
            dest.mkdir()
            start = perf_counter()
            result = run_batch(path, dest, recovery="new", **opts)
            assert result["summary"]["success"] == 1, result
            if kind == "B":
                with (dest / "06_Atlas/06_atlas/pages.csv").open(
                    encoding="utf-8-sig"
                ) as stream:
                    assert [int(r["services"]) for r in csv.DictReader(stream)] == [
                        n // 4
                    ] * 4
            elif kind == "C":
                with (dest / "04_Analysis/04_corners/report.csv").open(
                    encoding="utf-8-sig"
                ) as stream:
                    assert sum(1 for r in csv.DictReader(stream)) == n * 5
            elif kind == "D":
                assert (
                    next(r for r in result["files"][0]["steps"] if r["id"] == "delta")[
                        "counts"
                    ]["review"]
                    == n
                )
            else:
                with (dest / "04_Analysis/04_result.csv").open(
                    encoding="utf-8-sig"
                ) as stream:
                    assert (
                        sum(1 for r in csv.DictReader(stream) if float(r["z"]) == -0.25)
                        == n
                    )
            print(
                kind,
                n,
                round(perf_counter() - start, 3),
                sum(p.stat().st_size for p in dest.rglob("*") if p.is_file()),
            )
rows = [dict(duration_s=2, status="success")] * 300
times = []
for _ in range(3):
    start = perf_counter()
    for i in range(10000):
        estimate(rows, (300, 400, 10))
    times.append((perf_counter() - start) * 100)
print("ETA microseconds per refresh", statistics.median(times))
del opts
app.exitQgis()
