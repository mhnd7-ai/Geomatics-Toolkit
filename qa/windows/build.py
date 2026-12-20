"""Build a synthetic offline acceptance lab in a new directory using QGIS Python."""

import csv
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT), "/usr/share/qgis/python/plugins"]
from qgis.core import (
    Qgis,
    QgsApplication,
    QgsProject,
    QgsRasterLayer,
    QgsVectorLayer,
    QgsLayoutItemLabel,
    QgsLayoutItemMap,
    QgsLayoutPoint,
    QgsLayoutSize,
    QgsPrintLayout,
)
from qgis.PyQt.QtCore import Qt, QRectF
from qgis.PyQt.QtGui import QFont, QColor
from survey_tools.pages import pdf, paint, text, INK, ACCENT, PAPER
from survey_tools.templates import TEMPLATES


def guide(root):
    chapters = []
    md = [
        "# دليل اختبار Survey Tools 1.7.1 على ويندوز",
        "QGIS Desktop 3.44.16 · نسخة تجريبية · بيانات تعليمية فقط",
    ]
    with (root / "Checklist.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        rows = csv.writer(stream)
        rows.writerow(
            [
                "ID",
                "الاختبار",
                "Test",
                "الخطوات",
                "المتوقع",
                "Expected",
                "Status الحالة",
                "Actual الفعلي",
                "Seconds",
                "Peak RAM MB",
                "CPU %",
                "Screenshot",
                "Notes",
            ]
        )
        for line in (HERE / "cases.txt").read_text(encoding="utf8").splitlines():
            if line.startswith("# "):
                chapters.append((line[2:], []))
                md.append("#" + line)
                continue
            ident, ar, en, how, expected, ref = line.split("|")
            rows.writerow(
                [
                    ident,
                    ar,
                    en,
                    how,
                    expected,
                    ref,
                    "NOT TESTED",
                    "",
                    "",
                    "",
                    "",
                    ident + ".png",
                    "",
                ]
            )
            chapters[-1][1].append((ident, ar, en, how, expected))
            md.extend(
                [
                    f"### {ident} · {ar} — {en}",
                    how,
                    expected,
                    f"اسم الصورة `{ident}.png`",
                ]
            )
    (root / "Guide-AR.md").write_text("\n\n".join(md) + "\n", encoding="utf8")

    def para(p, y, value, color):
        p.setLayoutDirection(Qt.RightToLeft)
        font = QFont("DejaVu Sans")
        font.setPixelSize(37)
        p.setFont(font)
        p.setPen(QColor(color))
        flags = int(Qt.AlignRight | Qt.AlignTop | Qt.TextWordWrap)
        rect = QRectF(130, y, 1840, 800)
        h = p.boundingRect(rect, flags, value).height()
        p.drawText(rect, flags, value)
        return y + h + 18

    def draw(p):
        p.fillRect(0, 0, 2100, 300, QColor(INK))
        text(
            p,
            110,
            25,
            1870,
            85,
            "SURVEY TOOLS   /   1.7.1      •      WINDOWS   /   QGIS 3.44.16",
            37,
            "#7fe3ce",
            True,
        )
        text(p, 110, 115, 1870, 130, heading, 69, "white", True, True)
        y = 355
        for ident, ar, en, how, expected in items:
            p.fillRect(100, int(y), 1900, 88, QColor(PAPER))
            text(p, 128, y, 1060, 88, ident + "    " + en, 36, ACCENT, True)
            text(p, 1190, y, 780, 88, ar, 43, INK, True, True)
            y = para(p, y + 105, how, INK)
            y = para(p, y, expected, ACCENT) + 30
        if y > 2810:
            raise ValueError((heading, y))
        p.fillRect(100, 2820, 1900, 4, QColor(ACCENT))
        text(p, 115, 2840, 320, 80, f"{n} / {len(chapters)}", 37, INK, True)
        text(
            p,
            450,
            2840,
            1540,
            80,
            "دليل اختبار اللابتوب   •   نسخة تجريبية   •   احفظ صورة كل بند برقمه",
            34,
            INK,
            False,
            True,
        )

    with pdf(root / "Guide-AR.pdf", 150) as (writer, painter):
        for n, (heading, items) in enumerate(chapters, 1):
            if n > 1 and not writer.newPage():
                raise OSError("Cannot append guide page")
            paint(painter, draw, 2100, 2970)


def project(lab):
    project = QgsProject.instance()
    project.clear()
    project.setFilePathStorage(Qgis.FilePathType.Relative)
    layers = {}
    for package, names in [
        ("qgis_field_practice", ("alignment", "station", "parcel")),
        ("neighborhood_services", ("neighborhoods", "schools")),
    ]:
        for name in names:
            layer = QgsVectorLayer(
                f"{lab / package}.gpkg|layername={name}", name, "ogr"
            )
            if not layer.isValid():
                raise ValueError(name)
            project.addMapLayer(layer)
            layers[name] = layer
    for name in ("A", "B"):
        raster = QgsRasterLayer(str(lab / (name + ".tif")), name)
        if not raster.isValid():
            raise ValueError(name)
        project.addMapLayer(raster)
    for node in project.layerTreeRoot().findLayers():
        node.setItemVisibilityChecked(node.name() in ("neighborhoods", "schools"))
    areas = layers["neighborhoods"]
    project.setCrs(areas.crs())
    areas.renderer().symbol().setColor(QColor("#abdcd5"))
    layers["schools"].renderer().symbol().setColor(QColor("#b64119"))
    layout = QgsPrintLayout(project)
    layout.initializeDefaults()
    layout.setName("LabLayout")
    frame = QgsLayoutItemMap(layout)
    frame.attemptResize(QgsLayoutSize(180, 140))
    frame.attemptMove(QgsLayoutPoint(18, 35))
    frame.setLayers([layers["schools"], areas])
    frame.setKeepLayerSet(True)
    layout.addLayoutItem(frame)
    frame.zoomToExtent(areas.extent())
    for key, caption, x, y in [
        ("title", "District", 18, 10),
        ("services", "Schools", 212, 45),
        ("page", "Page", 212, 165),
    ]:
        label = QgsLayoutItemLabel(layout)
        label.setId(key)
        label.setText(caption)
        label.attemptResize(QgsLayoutSize(75, 15))
        label.attemptMove(QgsLayoutPoint(x, y))
        layout.addLayoutItem(label)
    if not project.layoutManager().addLayout(layout):
        raise ValueError("Cannot attach layout")
    from qgis.core import QgsReferencedRectangle

    bounds = areas.extent()
    bounds.scale(1.2)
    project.viewSettings().setDefaultViewExtent(
        QgsReferencedRectangle(bounds, areas.crs())
    )
    if not project.write(str(lab / "SurveyLab.qgz")):
        raise OSError("Cannot write project")
    project.clear()
    # Locked layout layers keep absolute fallback sources even in relative mode.
    path = lab / "SurveyLab.qgz"
    with ZipFile(path) as source:
        entries = {key: source.read(key) for key in source.namelist()}
    with ZipFile(path, "w", compression=ZIP_DEFLATED) as out:
        for key, data in entries.items():
            if key.endswith(".qgs"):
                data = data.replace((lab.as_posix() + "/").encode(), b"./")
                data = re.sub(rb'(saveUser(?:Full)?)="[^"]*"', rb'\1=""', data)
            out.writestr(key, data)


def workflow(path, steps):
    path.write_text(
        json.dumps(dict(version=1, steps=steps), indent=2, ensure_ascii=False),
        encoding="utf8",
    )


def populate(root):
    lab = root / "Lab"
    dest = root / "Plugin"
    expected = root / "Expected"
    for folder in (lab, dest, expected, root / "Evidence", lab / "invalid"):
        folder.mkdir()
    guide(root)
    shutil.copy(ROOT / "dist/survey_tools-1.7.1.zip", dest)
    shutil.copy(ROOT / "LICENSE", root)
    for filename in (
        "neighborhood_services.gpkg",
        "qgis_field_practice.gpkg",
        "survey_points.csv",
        "revisit_points.csv",
        "plugin_points.csv",
        "loop.json",
        "reports.json",
        "atlas.json",
        "batch_xy.json",
    ):
        shutil.copy(ROOT / "examples" / filename, lab)
    shutil.copytree(ROOT / "examples/batch", lab / "batch")
    for tif in ("A.tif", "B.tif"):
        shutil.copy(HERE / tif, lab)
    (lab / "legs.txt").write_text("A,90,100\nB,90,101\nC,90,100\nD,90,100\n")
    for name, value in (
        ("01-longitude", "A,181,2"),
        ("02-invalid", "A,nan,1"),
        ("03-good", "B,30,31"),
    ):
        (lab / "invalid" / (name + ".csv")).write_text("id,x,y\n" + value + "\n")
    with (lab / "big.csv").open("w") as stream:
        stream.write("id,x,y\n")
        for i in range(100000):
            stream.write(f"{i + 1:06d},30.{i % 1000:03d},20.{i // 1000:03d}\n")
    for i, doc in enumerate(TEMPLATES, 1):
        workflow(lab / f"{i:02}.json", doc["steps"])
    sample = dict(
        files=[
            dict(
                file="training.csv",
                status="success",
                steps=[
                    dict(id=key, status="success", error="", duration_s=0.0)
                    for key in ("read", "check")
                ],
            )
        ]
    )
    (lab / "training-log.json").write_text(json.dumps(sample))
    workflow(
        lab / "more.json",
        [
            dict(
                id="line",
                operation="load_layer",
                params=dict(source="qgis_field_practice.gpkg", name="alignment"),
            ),
            dict(
                id="distance",
                operation="layer_report",
                params=dict(
                    layer=dict(step="line", output="layer"),
                    destination="distance",
                    options=dict(type="distance", language="ar"),
                ),
            ),
            *[
                dict(
                    id=k,
                    operation="file_report",
                    params=dict(
                        source="training-log.json",
                        destination=k,
                        options=dict(type=k, language="ar"),
                    ),
                )
                for k in ("batch", "workflow")
            ],
        ],
    )
    project(lab)
    import processing

    with TemporaryDirectory() as tmp:
        for name in ("03", "04", "05", "atlas", "reports", "more"):
            out = Path(tmp) / name
            out.mkdir()
            processing.run(
                "surveytools:workflow",
                dict(WORKFLOW=str(lab / (name + ".json")), OUTPUT=str(out)),
            )
        base = Path(tmp)
        shutil.copy(base / "03/repeat_report.csv", expected / "repeat.csv")
        shutil.copy(base / "04/districts.csv", expected)
        shutil.copytree(base / "atlas/schools", expected / "Atlas")
        for name in ("reports", "more"):
            for path in (base / name).iterdir():
                if path.is_dir():
                    shutil.copytree(path, expected / "Reports" / path.name)
        with (expected / "measurements.csv").open("w") as table:
            table.write("quantity,ellipsoidal,grid\n")
            for stem, key, grid in [
                ("lengths", "length_m", 70),
                ("areas", "area_m2", 1200),
            ]:
                with (base / f"05/{stem}.csv").open() as file:
                    table.write(f"{key},{next(csv.DictReader(file))[key]},{grid}\n")
    (root / "Evidence/README.txt").write_text(
        "Save Results.csv and redacted screen captures here. No automatic upload.\n"
    )
    (root / "START.txt").write_text(
        "Open Guide-AR.pdf first. Install only the ZIP inside Plugin. Use a disposable profile. Open Lab/SurveyLab.qgz. Compare with Expected and record results in Evidence.\n",
        encoding="utf8",
    )
    files = sorted(p for p in root.rglob("*") if p.is_file())
    (root / "SHA256SUMS.txt").write_text(
        "".join(
            hashlib.sha256(p.read_bytes()).hexdigest()
            + "  "
            + p.relative_to(root).as_posix()
            + "\n"
            for p in files
        ),
        encoding="utf8",
    )


def main():
    from processing.core.Processing import Processing
    from survey_tools.service_workflow import SurveyProvider

    output = Path(sys.argv[1]).resolve()
    app = QgsApplication([], False)
    app.setPrefixPath("/usr", True)
    app.initQgis()
    Processing.initialize()
    provider = SurveyProvider()
    app.processingRegistry().addProvider(provider)
    with TemporaryDirectory() as folder:
        root = Path(folder)
        populate(root)
        with ZipFile(output, "x", compression=ZIP_DEFLATED) as archive:
            for path in sorted(root.rglob("*")):
                if path.is_file():
                    archive.write(path, path.relative_to(root).as_posix())
    app.processingRegistry().removeProvider(provider)
    app.exitQgis()


if __name__ == "__main__":
    main()
