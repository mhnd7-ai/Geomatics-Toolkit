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

from survey_tools.excel import workbook
from survey_tools.pages import pdf, paint, text, ACCENT, INK
from qa.phase3d.guide import paragraph
from qgis.PyQt.QtGui import QImage
from qgis.PyQt.QtCore import QRectF

QA = ROOT / "docs/qa/v1.8.1"
NAMES = "Installable-Plugin Synthetic-Data Ready-QGIS-Project Full-Workflow-Presets Cleaning-and-Validation Recovery-Tests Excel-Examples Atlas-Examples PDF-Reports Expected-Results Arabic-Testing-Guide Final-Checklist QA-Evidence".split()
PLUGIN = "survey_tools-1.8.1.zip"


def guide(d):
    md = (QA / "final-acceptance-ar.md").read_text(encoding="utf8")
    path = d[11] / "FINAL_MANUAL_TESTING_AR.md"
    path.write_text(md, encoding="utf8")
    sections = md.split("\n## ")
    with pdf(path.with_suffix(".pdf")) as (writer, painter):

        def page(lines, number):
            if number > 1 and not writer.newPage():
                raise OSError("Page creation failed")

            def draw(p):
                text(
                    p,
                    120,
                    65,
                    1860,
                    130,
                    "GEOMATICS     /     1.8.1    •    Windows     /     QGIS 3.44.16",
                    48,
                    ACCENT,
                    True,
                )
                y = 235
                for line in lines:
                    if line.strip():
                        y = paragraph(
                            p,
                            y,
                            line.strip("# "),
                            ACCENT if line.startswith("#") else INK,
                            46 if line.startswith("#") else 38,
                        )
                if y > 2800:
                    raise ValueError(("Guide overflow", number, y))
                text(
                    p,
                    120,
                    2810,
                    1860,
                    75,
                    f"FIELD TEST      /      {number}",
                    36,
                    ACCENT,
                    True,
                )

            paint(painter, draw, 2100, 2970)

        page(sections[0].splitlines(), 1)
        for n, i in enumerate(range(1, len(sections), 2), 2):
            page(("\n".join("# " + s for s in sections[i : i + 2])).splitlines(), n)
        picture = QImage(str(QA / "desktop/builder-ar.png"))
        if not picture.isNull():
            if not writer.newPage():
                raise OSError("Page creation failed")

            def screenshot(p):
                paragraph(
                    p,
                    120,
                    "دليل الأزرار • لقطة حقيقية من لينكس، شكل ويندوز ممكن يختلف",
                    ACCENT,
                    48,
                )
                h = min(2010, 1860 * picture.height() / picture.width())
                p.drawImage(QRectF(120, 400, 1860, h), picture)
                paragraph(
                    p,
                    460 + h,
                    "فوق هتلاقي اللغة وفتح الملف ومجلد النتائج. في النص الباني ومداخل الخطوات. تحت راقب الحالة وشريط التقدّم وزر الإلغاء.",
                )

            paint(painter, screenshot, 2100, 2970)
    with workbook(
        d[12] / "FINAL_ACCEPTANCE_CHECKLIST.xlsx",
        [
            "Test ID",
            "Feature / الاختبار",
            "Expected / المتوقع",
            "Actual / الفعلي",
            "Pass or Fail",
            "Screenshot filename",
            "Notes / ملاحظات",
        ],
        {"QGIS": "3.44.16", "Plugin": "1.8.1 Experimental"},
        rtl=True,
        sheet="Acceptance",
    ) as append:
        for n, s in enumerate(sections[1:], 1):
            title, body = s.strip().split("\n", 1)
            append(
                [
                    n,
                    title,
                    body.split("النجاح • ")[1].split("\n")[0],
                    None,
                    None,
                    f"T{n:02}.png",
                    None,
                ]
            )


def make(base):
    import processing

    d = [base] + [base / f"{i:02}-{s}" for i, s in enumerate(NAMES, 1)]
    for folder in d[1:]:
        folder.mkdir()
    with ZipFile(ROOT / "dist/Geomatics-QGIS-Phase3D-Testing-Kit.zip") as prior:
        for path in prior.namelist():
            if path == "07-Validation-Examples/issues.gpkg":
                continue  # same two layers as the cleaning fixture
            if "/" not in path:
                continue
            prefix, leaf = path.split("/", 1)
            i = {2: 2, 3: 3, 5: 4, 6: 5, 7: 5, 8: 6}.get(int(prefix[:2]))
            if i and not (i == 4 and leaf.endswith(".json")):
                out = d[i] / leaf
                out.parent.mkdir(exist_ok=True, parents=True)
                if out.exists() and prior.read(path) != out.read_bytes():
                    raise ValueError(path)
                out.write_bytes(prior.read(path))
    shutil.copy(ROOT / "dist" / PLUGIN, d[1])
    shutil.copy(ROOT / "LICENSE", d[1])
    (d[6] / "README.txt").write_text(
        "Use batch_xy.json with Folder = batch. See T09. Never overwrite an existing export."
    )
    (d[5] / "bad.csv").write_text(
        "point_number,easting,northing,elevation\n001,1,2,0\n002,3,4,NaN\n001,1,2,9\n"
    )
    (d[5] / "diagnose.json").write_text(
        json.dumps(
            dict(
                version=1,
                steps=[
                    dict(
                        id="check",
                        operation="diagnose",
                        params=dict(
                            source="bad.csv",
                            destination="diagnostic",
                            mode="quarantine",
                        ),
                    )
                ],
            )
        )
    )
    for kind in "ABCD":
        (d[4] / (kind + ".json")).write_text(
            json.dumps(
                preset(
                    kind,
                    organized=True,
                    layout="table" if kind == "A" else "statistics",
                    spreadsheet=True,
                ),
                indent=2,
            ),
            encoding="utf8",
        )
    with TemporaryDirectory() as tmp:
        for name in ["A", "B", "C", "D", "preview", "safe", "inspect", "diagnose"]:
            folder = Path(tmp) / name
            folder.mkdir()
            source = d[4 if name in "ABCD" else 5] / (name + ".json")
            start = perf_counter()
            processing.run(
                "surveytools:workflow", dict(WORKFLOW=str(source), OUTPUT=str(folder))
            )
            print(name, round(perf_counter() - start, 3))
            if name == "B":
                shutil.copytree(folder / "06_Atlas/06_atlas", d[8] / "schools")
            if name in "ABCD":
                shutil.copy(
                    folder / "10_Final_Summary/10_summary.json",
                    d[10] / (name + ".json"),
                )
                if name != "D":
                    shutil.copy(
                        folder / "08_Excel/08_table/results.xlsx",
                        d[7] / (name + ".xlsx"),
                    )
            for path in folder.rglob("report.pdf"):
                if path.parent.name.startswith(("02", "04", "07")) or name in (
                    "safe",
                    "inspect",
                    "preview",
                ):
                    for target, ext in [(7, "xlsx"), (9, "pdf"), (10, "json")]:
                        shutil.copy(
                            path.with_suffix("." + ext),
                            d[target] / (name + "_" + path.parent.name + "." + ext),
                        )
        shutil.copytree(Path(tmp) / "diagnose/diagnostic", d[10] / "diagnostic")
    guide(d)
    for p in (QA / "desktop").glob("*.png"):
        shutil.copy(p, d[13])
    for filename in ("cycles.txt", "combined.txt", "candidate.txt"):
        shutil.copy(QA / filename, d[13])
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
