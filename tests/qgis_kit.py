"""Run inside the desktop probe with the installed candidate provider."""

import csv
import json
from pathlib import Path
from desktop_workspace import desktop_directory
from zipfile import ZipFile

import processing
from qgis.core import QgsProject, QgsVectorLayer


def rows(path):
    with path.open(encoding="utf-8-sig") as stream:
        return list(csv.DictReader(stream))


def verify(root, log):
    project = QgsProject.instance()
    with desktop_directory() as tmp:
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


def verify_3d(root, log):
    """Unpack the new kit away from the source tree and run delivered JSON."""
    import json
    import hashlib
    from qgis.core import QgsProcessingException
    from time import perf_counter

    project = QgsProject.instance()

    def snapshot(lab):
        return {
            p.name: hashlib.sha256(p.read_bytes()).digest()
            for p in lab.iterdir()
            if p.is_file()
        }

    with desktop_directory() as tmp:
        home = Path(tmp) / "download"
        with ZipFile(root / "dist/Geomatics-QGIS-Phase3D-Testing-Kit.zip") as z:
            assert (
                z.read("01-Plugin/survey_tools-1.8.0.zip")
                == (root / "dist/survey_tools-1.8.0.zip").read_bytes()
            )
            z.extractall(home)
        moved = home.rename(Path(tmp) / "تجربة المشروع")
        lab = moved / "05-Full-Workflow-Presets"
        before = snapshot(lab)
        try:
            assert project.read(str(moved / "03-QGIS-Project/SurveyLab.qgz"))
            assert len(project.mapLayers()) == 7 and all(
                layer.isValid() for layer in project.mapLayers().values()
            )
            for name in ("A", "B", "C", "D", "safe", "preview", "inspect", "invalid"):
                source = (
                    lab
                    if name in "ABCD"
                    else moved
                    / (
                        "06-Cleaning-Examples"
                        if name in ("safe", "preview")
                        else "07-Validation-Examples"
                    )
                )
                out = moved / name
                out.mkdir()
                t = perf_counter()
                try:
                    processing.run(
                        "surveytools:workflow",
                        dict(WORKFLOW=str(source / (name + ".json")), OUTPUT=str(out)),
                    )
                    assert name != "invalid"
                except QgsProcessingException:
                    if name != "invalid":
                        raise
                    assert (
                        "invalid_geometry" in (out / "review/report.json").read_text()
                    )
                if name in "ABCD":
                    data = json.loads(
                        (out / "10_summary.json").read_text(encoding="utf8")
                    )
                    assert data["status"] == "success"
                    assert (
                        data["operations"]
                        == json.loads(
                            (moved / f"12-Expected-Results/{name}.json").read_text(
                                encoding="utf8"
                            )
                        )["operations"]
                    )
                if name == "B":
                    assert [
                        int(r["services"]) for r in rows(out / "06_atlas/pages.csv")
                    ] == [2, 0, 1, 1]
                if name == "C":
                    assert len(rows(out / "04_corners/report.csv")) == 5
                if name == "D":
                    assert [
                        r["status"] for r in rows(out / "07_comparison/report.csv")
                    ] == ["within", "review", "missing", "new"]
                if name in ("preview", "safe", "inspect"):
                    summary = json.loads(
                        (out / "review/report.json").read_text(encoding="utf8")
                    )["summary"]
                    assert summary["records"] == 5 and summary["counts"][
                        "applied"
                    ] == int(name == "safe")
                print(
                    f"Phase 3D relocated {name} expectations PASSED {perf_counter() - t:.3f}s",
                    file=log,
                )
            assert snapshot(lab) == before
        finally:
            project.clear()


def verify_181(root,log):
    """Validate the shipped project and its relative inputs after relocation."""
    from hashlib import sha256
    from qgis.core import QgsProcessingException
    from survey_tools.workflow import load_workflow,plan,Paths
    from survey_tools.automation import Host,crs_check
    from qgis.core import QgsProcessingContext,QgsProcessingFeedback
    from survey_tools.batch import run_batch
    options=dict(registry=Host(QgsProcessingContext(),QgsProcessingFeedback()).registry(),crs_check=crs_check)
    with desktop_directory() as tmp:
        with ZipFile(root/"dist/Geomatics-QGIS-v1.8.1-Final-Testing-Kit.zip") as z:
            z.extractall(Path(tmp)/"download")
        moved=(Path(tmp)/"download").rename(Path(tmp)/"نقل 181")
        def snapshot():
            return {p:sha256(p.read_bytes()).digest() for p in moved.rglob("*") if p.is_file()}
        before=snapshot()
        project=QgsProject.instance()
        try:
            assert project.read(str(moved/"03-Ready-QGIS-Project/SurveyLab.qgz"))
            assert len(project.mapLayers())==7 and all(layer.isValid() for layer in project.mapLayers().values())
            for name in ("A","B","C","D","preview","safe","inspect","invalid","diagnose"):
                source=moved/("04-Full-Workflow-Presets" if len(name)==1 else "05-Cleaning-and-Validation")/(name+".json")
                out=Path(tmp)/name
                out.mkdir()
                try:
                    result=processing.run("surveytools:workflow",dict(WORKFLOW=str(source),OUTPUT=str(out)))
                    assert name!="invalid" and Path(result["REPORT"]).is_file()
                except QgsProcessingException:
                    assert name=="invalid" and "invalid_geometry" in (out/"review/report.json").read_text(encoding="utf8")
                if len(name)==1:
                    report=json.loads((out/"10_Final_Summary/10_summary.json").read_text(encoding="utf8"))
                    assert report["status"]=="success" and report["issues"]==int(name=="B")
                    assert all((out/p).is_file() for p in report["files"])
                    if name=="A":
                        points=rows(out/"07_Reports/07_coordinates/report.csv")
                        assert len(points)==3 and abs(float(points[0]["x"])-29.907222957)<1e-7 and float(points[2]["z"])==-0.25
                    if name=="B":
                        assert [int(r["services"]) for r in rows(out/"06_Atlas/06_atlas/pages.csv")]==[2,0,1,1]
                    if name=="C":
                        parcel=rows(out/"07_Reports/07_parcel/report.csv")[0]
                        assert abs(float(parcel["area_m2"])-1200.9606)<0.001 and abs(float(parcel["perimeter_m"])-140.056)<0.001
                    if name=="D":
                        assert [r["status"] for r in rows(out/"07_Reports/07_comparison/report.csv")]==["within","review","missing","new"]
                elif name=="diagnose":
                    assert len(rows(out/"diagnostic/valid.csv"))==1
                elif name!="invalid":
                    assert len(rows(out/"review/report.csv"))==5
                print("1.8.1 relocated",name,"PASSED",file=log)
            lab=moved/"02-Synthetic-Data"
            for path in lab.glob("*.json"):
                if path.name in ("training-log.json","loop.json"):continue
                doc=load_workflow(path,**options)
                plan(doc,Paths(lab,Path(tmp),lab/"big.csv"),**options)
            folder=moved/"06-Recovery-Tests"
            dest=Path(tmp)/"batch"
            dest.mkdir()
            for mode in ("new","resume"):
                result=run_batch(folder/"batch_xy.json",dest,folder=folder/"batch",recovery=mode,**options)
                assert result["summary"]["success"]==2
            print("1.8.1 project, references and batch resume PASSED",file=log)
        finally:
            project.clear()
        assert before==snapshot()
