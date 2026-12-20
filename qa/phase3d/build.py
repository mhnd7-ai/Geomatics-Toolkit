"""Build an offline Windows lab. Requires Debian QGIS bindings and Processing."""

import hashlib
import json
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
from time import perf_counter
from zipfile import ZipFile, ZIP_DEFLATED

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT), "/usr/share/qgis/python/plugins"]
from qgis.core import QgsApplication, QgsProject
from survey_tools.presets import preset
from survey_tools.service_workflow import SurveyProvider

NAMES = "Plugin Synthetic-Data QGIS-Project Workflow-Templates Full-Workflow-Presets Cleaning-Examples Validation-Examples Recovery-Tests Excel-Examples Atlas-Examples PDF-Reports Expected-Results Arabic-Testing-Guide Test-Checklist QA-Evidence".split()


def write(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding="utf8")


def make(base):
    import processing

    dirs = [base] + [base / f"{i:02}-{name}" for i, name in enumerate(NAMES, 1)]
    for directory in dirs[1:]:
        directory.mkdir()
    shutil.copy(ROOT / "dist/survey_tools-1.8.0.zip", dirs[1])
    shutil.copy(ROOT / "LICENSE", dirs[1])
    with ZipFile(ROOT / "dist/Geomatics-Windows-QA-1.7.1.zip") as old:
        for entry in old.namelist():
            if entry.startswith("Lab/"):
                path = dirs[2] / entry[4:]
                path.parent.mkdir(exist_ok=True)
                path.write_bytes(old.read(entry))
    for path in list(dirs[2].iterdir()):
        if path.suffix in (".gpkg", ".tif", ".qgz"):
            shutil.copy(path, dirs[3])
        if path.suffix in (".gpkg", ".csv") and path.name != "big.csv":
            shutil.copy(path, dirs[5])
        if path.suffix == ".json":
            shutil.copy(path, dirs[4])

    for path in dirs[5].iterdir():
        shutil.copy(path, dirs[4])
    for i in [4, 8]:
        shutil.copytree(dirs[2] / "batch", dirs[i] / "batch")
        shutil.copy(dirs[2] / "batch_xy.json", dirs[i])
    (dirs[2] / "SurveyLab.qgz").unlink()
    for kind in "ABCD":
        write(dirs[5] / (kind + ".json"), preset(kind))
    from osgeo import ogr, osr

    srs = osr.SpatialReference()
    srs.ImportFromEPSG(32635)
    for i in [6, 7]:
        db = ogr.GetDriverByName("GPKG").CreateDataSource(str(dirs[i] / "issues.gpkg"))
        for name, typ, wkts in [
            (
                "points",
                ogr.wkbPoint25D,
                ["POINT Z (1 2 0)", "POINT Z (1 2 -1)", "POINT Z (1.002 2 3)"],
            ),
            ("invalid", ogr.wkbPolygon, ["POLYGON((0 0,2 2,2 0,0 2,0 0))"]),
        ]:
            layer = db.CreateLayer(name, srs, typ)
            for field in ["id", "note"]:
                layer.CreateField(ogr.FieldDefn(field, ogr.OFTString))
            for j, wkt in enumerate(wkts):
                f = ogr.Feature(layer.GetLayerDefn())
                f.SetField("id", ["001", "001", "002"][j])
                f.SetField("note", ["  مدرسة  ", "=1+1", "ok"][j])
                f.SetGeometry(ogr.CreateGeometryFromWkt(wkt))
                if layer.CreateFeature(f):
                    raise ValueError("Fixture failed")
            layer = f = None
        db = None
    for i, mode in [(6, "preview"), (6, "safe"), (7, "inspect"), (7, "invalid")]:
        config = dict(id="id", language="ar", near=0.01, maps=True)
        if i == 6:
            config.update(mode=mode)
        write(
            dirs[i] / (mode + ".json"),
            dict(
                version=1,
                steps=[
                    dict(
                        id="source",
                        operation="load_layer",
                        params=dict(
                            source="issues.gpkg",
                            name="invalid" if mode == "invalid" else "points",
                        ),
                    ),
                    dict(
                        id="review",
                        operation="clean" if i == 6 else "inspect_data",
                        params=dict(
                            layer=dict(step="source", output="layer"),
                            destination="review",
                            options=config,
                        ),
                    ),
                ],
            ),
        )
    (dirs[8] / "README.txt").write_text(
        "Use new checkpoint with batch_xy.json and folder batch. See R1 and R2. Only change disposable copies."
    )
    (dirs[15] / "README.txt").write_text(
        "Store redacted screenshots and a copy of the checklist here. No automatic upload."
    )
    with TemporaryDirectory() as tmp:
        for name in ["A", "B", "C", "D", "safe", "inspect"]:
            folder = Path(tmp) / name
            folder.mkdir()
            source = dirs[6 if name == "safe" else 7 if name == "inspect" else 5] / (
                name + ".json"
            )
            start = perf_counter()
            processing.run(
                "surveytools:workflow", dict(WORKFLOW=str(source), OUTPUT=str(folder))
            )
            print(name, round(perf_counter() - start, 3))
            if name == "B":
                shutil.copytree(folder / "06_atlas", dirs[10] / "schools")
            for path in folder.glob("*/report.pdf"):
                if path.parent.name.startswith(("02", "07", "04")) or name in (
                    "safe",
                    "inspect",
                ):
                    stem = name + "_" + path.parent.name
                    for index, ext in [(9, "xlsx"), (11, "pdf"), (12, "json")]:
                        shutil.copy(
                            path.with_suffix("." + ext),
                            dirs[index] / (stem + "." + ext),
                        )
            if name in "ABCD":
                shutil.copy(folder / "10_summary.json", dirs[12] / (name + ".json"))
    shutil.copy(HERE / "generate.py", dirs[2])
    from guide import generate

    generate(dirs)
    (base / "START.txt").write_text(
        "Open 13-Arabic-Testing-Guide. Install only the ZIP in 01-Plugin. Keep all folders together."
    )
    (base / "SHA256SUMS.txt").write_text(
        "".join(
            hashlib.sha256(p.read_bytes()).hexdigest()
            + "  "
            + p.relative_to(base).as_posix()
            + "\n"
            for p in sorted(base.rglob("*"))
            if p.is_file()
        ),
        encoding="utf8",
    )


def main():
    from processing.core.Processing import Processing

    app = QgsApplication([], False)
    app.setPrefixPath("/usr", True)
    app.initQgis()
    Processing.initialize()
    provider = SurveyProvider()
    app.processingRegistry().addProvider(provider)
    with TemporaryDirectory() as tmp:
        make(Path(tmp))
        with ZipFile(sys.argv[1], "x", compression=ZIP_DEFLATED) as z:
            for file in sorted(Path(tmp).rglob("*")):
                if file.is_file():
                    z.write(file, file.relative_to(tmp).as_posix())
    QgsProject.instance().clear()
    app.processingRegistry().removeProvider(provider)
    app.exitQgis()


if __name__ == "__main__":
    main()
