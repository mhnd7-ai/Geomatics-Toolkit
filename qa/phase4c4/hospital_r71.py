"""Exercise registered Processing plugin using synthetic image-only and mixed pages."""
import json
import os
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

from qgis.core import Qgis, QgsApplication, QgsProcessingContext, QgsProcessingFeedback
from qgis.PyQt.QtGui import QFont, QImage, QPainter, QPdfWriter


def fixture(path, mixed=False):
    writer = QPdfWriter(str(path))
    writer.setResolution(150)
    page = QPainter(writer)
    font = QFont("DejaVu Sans")
    font.setPixelSize(44)
    for i, places in enumerate(
        [[("Alexandria", "137"), ("Cairo", "371")], [("North", "24"), ("South", "52")]]
    ):
        if i:
            assert writer.newPage()
        image = QImage(1200, 1600, QImage.Format_RGB32)
        image.fill(0xFFFFFFFF)
        native = mixed and i
        painter = page if native else QPainter(image)
        painter.setFont(font)
        for y, (name, count) in enumerate([("City", "Hospitals"), *places], 1):
            painter.drawText(80, y * 90, name)
            painter.drawText(600, y * 90, count)
        if not native:
            painter.end()
            page.drawImage(0, 0, image)
    page.end()
    del writer


def verify():
    from survey_tools.service_workflow import SurveyProvider

    registry = QgsApplication.processingRegistry()
    provider = SurveyProvider()
    assert registry.addProvider(provider)
    try:
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            scan = root / "scan.pdf"
            mixed = root / "mixed.pdf"
            fixture(scan)
            fixture(mixed, True)

            def run(name, path, mode, **extra):
                alg = registry.createAlgorithmById("surveytools:hospital_extract")
                assert alg
                out = root / name
                params = dict(
                    INPUT=str(path),
                    ISO3="EGY",
                    SOURCE="Synthetic QA",
                    OUTPUT=str(out),
                    OCR=mode,
                    COLUMN="" if name == "missing" or mode >= 6 else "1/1",
                    **extra,
                )
                feedback = QgsProcessingFeedback()
                _result, ok = alg.run(params, QgsProcessingContext(), feedback)
                records = (
                    [
                        json.loads(s)
                        for s in (out / "review.jsonl")
                        .read_text(encoding="utf8")
                        .splitlines()
                    ]
                    if ok
                    else []
                )
                if name == "invalid":
                    assert (
                        not ok
                        and "year" in feedback.textLog().lower()
                        and not out.exists()
                    ), feedback.textLog()
                    return
                assert ok, feedback.textLog()
                expected = {"Alexandria": 137, "Cairo": 371, "North": 24, "South": 52}
                if mode in (1, 7):
                    expected = {"North": 24, "South": 52}
                assert {r["area"]: r["value"] for r in records} == expected, records
                assert all(
                    r["review"] == "required" and r["value"] == expected[r["area"]]
                    for r in records
                )
                if mode == 3:
                    assert len(records) == 4
                    assert all(
                        r["method"].startswith("ocr-tesseract-") and r["ocr"]["bbox"]
                        for r in records
                    )
                    assert [r["page"] for r in records] == [1, 1, 2, 2]
                    assert (out / "comparison.jsonl").is_file()
                    year = 2024 if extra.get("YEAR") else None
                    assert all(
                        r["year"] == year
                        and r["year_basis"] == ("provided" if year else "unknown")
                        for r in records
                    )
                return records

            discovered = run("discovery", mixed, 6)
            assert len(discovered) == 4 and {r["method"] for r in discovered} == {
                "pdf-native" if shutil.which("pdfimages") else "pdf-text-layer",
                "ocr-discovery",
            }
            assert all(r["cell_box"] and r["table_box"] for r in discovered)
            assert len(run("geometry", mixed, 7)) == 2
            assert len(run("vision", scan, 8)) == 4
            assert len(run("local", scan, 11)) == 4
            if not os.environ.get("SURVEY_DOCUMENT_PYTHON"):
                assert len(run("optional", scan, 10)) == 4
            print(
                "R7.3.1-A registered mixed, geometry, vision",
                Qgis.QGIS_VERSION,
                flush=True,
            )
            run("invalid", scan, 3, YEAR="bad")
            run("missing", scan, 3)
            run("blank", scan, 3, YEAR="")
            run("integer", mixed, 3, YEAR=2024)
            run("string", scan, 3, YEAR="2024")
            assert all(r["method"].startswith("ocr-") for r in run("always", scan, 2))
            assert all(r["method"] == "pdf-text" for r in run("never", mixed, 1))
            smart = run("smart", mixed, 4)
            assert all((r["method"] == "pdf-text") == (r["page"] == 2) for r in smart)
            cold = run("cold", scan, 5, LANG="auto")
            warm = run("warm", scan, 5, LANG="auto")
            assert [r["ocr"] for r in cold] == [r["ocr"] for r in warm]
            print(
                "R7.3 registered Processing mixed and cached",
                Qgis.QGIS_VERSION,
                flush=True,
            )
            auto = run("auto", mixed, 0)
            assert all((r["method"] == "pdf-text") == (r["page"] == 2) for r in auto)
            print(
                "R7.1 registered Processing",
                Qgis.QGIS_VERSION,
                "8 cases passed",
                flush=True,
            )
    finally:
        registry.removeProvider(provider)


if __name__ == "__main__":
    QgsApplication.setPrefixPath("/usr", True)
    app = QgsApplication([], True)
    app.initQgis()
    try:
        verify()
    finally:
        app.exitQgis()
