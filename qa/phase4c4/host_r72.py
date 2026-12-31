"""Independent image-only table through packaged QGIS Processing. Invented QA values."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from qgis.core import Qgis, QgsApplication, QgsProcessingContext, QgsProcessingFeedback
from qgis.PyQt.QtGui import QFont, QImage, QPainter, QPdfWriter


def verify():
    from survey_tools.service_workflow import SurveyProvider

    registry = QgsApplication.processingRegistry()
    provider = SurveyProvider()
    assert registry.addProvider(provider)
    try:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "fixture.pdf"
            image = QImage(1200, 1600, QImage.Format_RGB32)
            image.fill(0xFFFFFFFF)
            painter = QPainter(image)
            font = QFont("DejaVu Sans")
            font.setPixelSize(41)
            painter.setFont(font)
            for i, row in enumerate(
                [
                    ("Region", "Clinics", "Beds", "Hospitals"),
                    ("Total", "80", "740", "63"),
                    ("North Sinai", "37", "531", "41"),
                    ("South Sinai", "43", "209", "22"),
                ]
            ):
                for pos, value in zip((50, 440, 705, 925), row):
                    painter.drawText(pos, 100 + i * 90, value)
            painter.end()
            writer = QPdfWriter(str(path))
            writer.setResolution(150)
            pdf = QPainter(writer)
            pdf.drawImage(0, 0, image)
            pdf.end()
            del writer
            algorithm = registry.createAlgorithmById("surveytools:hospital_extract")
            feedback = QgsProcessingFeedback()
            out = Path(tmp) / "review"
            _, ok = algorithm.run(
                {
                    "INPUT": str(path),
                    "SOURCE": "synthetic QA",
                    "ISO3": "EGY",
                    "OCR": 3,
                    "LANG": "eng",
                    "OUTPUT": str(out),
                },
                QgsProcessingContext(),
                feedback,
            )
            assert ok, feedback.textLog()
            rows = [
                json.loads(line)
                for line in (out / "review.jsonl")
                .read_text(encoding="utf8")
                .splitlines()
            ]
            assert [(r["area"], r["value"]) for r in rows] == [
                ("Total", 63),
                ("North Sinai", 41),
                ("South Sinai", 22),
            ], rows
            assert all(
                r["method"].startswith("ocr-")
                and r["review"] == "required"
                and r["ocr"]["validation"]["layout"]
                for r in rows
            )
            print(
                "R7.2 registered Processing",
                Qgis.QGIS_VERSION,
                "hospital vs beds, total and directions passed",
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
