"""Run inside the desktop probe with the installed candidate provider."""

import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import processing
from qgis.core import QgsProject, QgsVectorLayer


def rows(path):
    with path.open(encoding="utf-8-sig") as stream:
        return list(csv.DictReader(stream))


def verify(root, log):
    project = QgsProject.instance()
    with TemporaryDirectory() as tmp:
        unpack = Path(tmp) / "download"
        with ZipFile(root / "dist/Geomatics-Windows-QA-1.7.1.zip") as kit:
            kit.extractall(unpack)
        moved = unpack.rename(Path(tmp) / "لابتوب ١")
        lab = moved / "Lab"
        try:
            assert project.read(str(lab / "SurveyLab.qgz"))
            layers = project.mapLayers().values()
            assert len(layers) == 7
            for layer in layers:
                assert (
                    layer.isValid()
                    and Path(layer.source().split("|")[0]).resolve().parent
                    == lab.resolve()
                )
            layout = project.layoutManager().layoutByName("LabLayout")
            assert len(layout.referenceMap().layers()) == 2
            for name in (
                "01",
                "02",
                "03",
                "04",
                "05",
                "reports",
                "more",
                "atlas",
                "batch_xy",
            ):
                out = moved / name
                out.mkdir()
                args = dict(WORKFLOW=str(lab / (name + ".json")), OUTPUT=str(out))
                if name == "batch_xy":
                    args["FOLDER"] = str(lab / "batch")
                processing.run("surveytools:workflow", args)
                print("Relocated workflow", name, file=log)
            for path, crs in (("01/validated.gpkg", 32635), ("02/points.gpkg", 4326)):
                points = QgsVectorLayer(str(moved / path), "test", "ogr")
                assert (
                    points.featureCount() == 3
                    and points.crs().authid() == f"EPSG:{crs}"
                )
                assert sorted(
                    f.geometry().constGet().z() for f in points.getFeatures()
                ) == [-0.25, 12.75, 13.15]
                del points
            assert rows(moved / "03/repeat_report.csv") == rows(
                moved / "Expected/repeat.csv"
            )
            assert [
                float(r["service_count"]) for r in rows(moved / "04/districts.csv")
            ] == [2, 0, 1, 1]
            for ref, name in zip(
                rows(moved / "Expected/measurements.csv"), ("lengths", "areas")
            ):
                assert (
                    abs(
                        float(rows(moved / f"05/{name}.csv")[0][ref["quantity"]])
                        - float(ref["ellipsoidal"])
                    )
                    < 1e-5
                )
            assert len(list((moved / "batch_xy").glob("*_checked.csv"))) == 2
            for ref in (moved / "Expected/Reports").iterdir():
                actual = (
                    moved
                    / (
                        "more"
                        if ref.name in ("workflow", "batch", "distance")
                        else "reports"
                    )
                    / ref.name
                )
                assert (actual / "report.pdf").read_bytes().startswith(b"%PDF")
                assert len(rows(actual / "report.csv")) == len(rows(ref / "report.csv"))
                assert (
                    json.loads((actual / "report.json").read_text())["metadata"]["type"]
                    == ref.name
                )
            processing.run(
                "surveytools:atlas",
                dict(
                    AREAS=project.mapLayersByName("neighborhoods")[0],
                    SERVICES=project.mapLayersByName("schools")[0],
                    NAME="district",
                    POPULATION="population",
                    OUTPUT=str(moved / "custom"),
                    LAYOUT="LabLayout",
                    DPI=96,
                ),
            )
            for name in ("custom", "atlas/schools"):
                assert [
                    int(r["services"]) for r in rows(moved / name / "pages.csv")
                ] == [2, 0, 1, 1]
                assert (moved / name / "atlas.pdf").read_bytes().startswith(b"%PDF")
            print(
                "Relocated kit, seven layers, two atlases and nine reports PASSED",
                file=log,
            )
        finally:
            project.clear()
