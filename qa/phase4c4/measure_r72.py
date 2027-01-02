"""Linux: one process per corpus document and method. Only reads local files."""

import argparse
import json
import resource
import subprocess
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from survey_tools.capmas_health_2024 import SOURCE
from survey_tools.hospital_extract import extract_file, integer, text_cells
from survey_tools.hospital_inputs import fingerprint, run_tool
from survey_tools.hospital_national import DOCUMENTS, URLS
from survey_tools.ocr_engine import CV2_AVAILABLE, OCREngine

CASES = {
    "EGY": ([30, 96, 97], "eng+ara"),
    "TZA": ([29], "eng"),
    "BDI": ([127], "fra"),
    "STP": ([38], "por"),
}


def processing(path, iso, url, pages, lang, mode="processing", events=None):
    from qgis.core import (
        Qgis,
        QgsApplication,
        QgsProcessingContext,
        QgsProcessingFeedback,
    )

    QgsApplication.setPrefixPath("/usr", True)
    app = QgsApplication([], True)
    app.initQgis()
    from survey_tools.service_workflow import SurveyProvider

    registry = app.processingRegistry()
    provider = SurveyProvider()
    assert registry.addProvider(provider)
    try:
        with TemporaryDirectory() as folder:
            output = Path(folder) / "result"
            alg = registry.createAlgorithmById("surveytools:hospital_extract")
            feedback = QgsProcessingFeedback()
            _, ok = alg.run(
                {
                    "INPUT": str(path),
                    "ISO3": iso,
                    "SOURCE": url,
                    "OCR": {
                        "processing": 3,
                        "discover": 6,
                        "geometry": 7,
                        "intelligent": 9,
                        "ai_pixels": 10,
                        "local_pixels": 11,
                        "adaptive": 12,
                    }.get(mode, 5),
                    "LANG": lang,
                    "PAGES": ",".join(map(str, pages)),
                    "OUTPUT": str(output),
                },
                QgsProcessingContext(),
                feedback,
            )
            if events is not None:
                for line in feedback.textLog().splitlines():
                    if line.startswith('{"event":'):
                        item = json.loads(line)
                        if item["event"] in {
                            "excluded",
                            "grid_retry",
                            "label_retry",
                            "label_retry_failed",
                            "grid_failed",
                            "routing",
                            "model_unavailable",
                            "fallback",
                            "grid_selection",
                        }:
                            events.append(item)
            assert ok, feedback.textLog()
            return Qgis.QGIS_VERSION, [
                json.loads(line)
                for line in (output / "review.jsonl")
                .read_text(encoding="utf8")
                .splitlines()
            ]
    finally:
        registry.removeProvider(provider)
        app.exitQgis()


def legacy(path, pages, lang, mode):
    # Isolate each historical pass for separate performance/memory measurements.
    with TemporaryDirectory() as folder:
        prefix = Path(folder) / "page"
        for page in pages:
            run_tool(
                "pdftoppm",
                "-f",
                str(page),
                "-l",
                str(page),
                "-singlefile",
                "-scale-to",
                "2800",
                "-png",
                str(path),
                str(prefix),
            )
            options = (
                ["6", "-c", "thresholding_method=2"] if mode == "adaptive" else [mode]
            )
            text = run_tool(
                "tesseract",
                str(prefix) + ".png",
                "stdout",
                "-l",
                lang,
                "--psm",
                *options,
                "-c",
                "preserve_interword_spaces=1",
            )
            for row in text_cells(page, "ocr-" + mode, text, lambda: None):
                try:
                    v = integer(row["raw"], ".")
                except ValueError:
                    v = None
                yield dict(
                    row, value=v, year=int(row["raw_year"]) if row["raw_year"] else None
                )


def measure(root, iso, mode):
    path = root / (iso + ".pdf")
    sha = fingerprint(path, lambda: None)
    assert sha == DOCUMENTS.get(iso, SOURCE["sha256"])
    url = URLS.get(iso, SOURCE["url"])
    pages, lang = CASES[iso]
    run = subprocess.run
    calls = []
    version = ""

    def trace(cmd, *args, **kwargs):
        tool = Path(cmd[0]).name
        if mode != "native":
            assert tool != "pdftotext"
        if tool == "tesseract":
            calls.append(cmd[cmd.index("--psm") + 1] if "--psm" in cmd else "info")
        return run(cmd, *args, **kwargs)

    start = time.monotonic()
    with patch.object(subprocess, "run", trace):
        if mode in ("processing", "cold", "warm"):
            version, rows = processing(path, iso, url, pages, lang, mode)
        elif mode == "engine":
            items = OCREngine(languages=lang).extract_candidates(
                path, {"iso3": iso, "source_url": url, "sha256": sha}, pages
            )
            rows = [
                {
                    "area": c.administrative_area,
                    "header": c.indicator_name,
                    "value": c.normalized_value,
                    "year": c.observation_year,
                    "page": c.page_number,
                    "row": c.row_number,
                    "column": c.column_number,
                    "method": "ocr-" + c.ocr_engine,
                    "review": c.review_status,
                    "sha256": c.document_sha256,
                    "ocr": {"validation": c.validation_results},
                }
                for c in items
            ]
        elif mode in ("6", "4", "adaptive"):
            rows = list(legacy(path, pages, lang, mode))
        else:
            rows = list(
                extract_file(
                    path,
                    iso3=iso,
                    source=url,
                    pages=pages,
                    language=lang,
                    ocr="never" if mode == "native" else "enhanced",
                )
            )
    if mode == "warm":
        assert not calls
    if mode == "cold":
        assert calls
    seconds = time.monotonic() - start
    if mode in ("processing", "cold", "warm", "production", "engine", "native"):
        assert rows, "empty output"
        assert all(r["review"] == "required" and r["sha256"] == sha for r in rows)
    assert all(r["method"].startswith("ocr-") == (mode != "native") for r in rows)
    return {
        "iso": iso,
        "mode": mode,
        "seconds": round(seconds, 3),
        "qgis": version,
        "opencv": CV2_AVAILABLE,
        "sha": sha,
        "calls": len(calls),
        "rss_kib": resource.getrusage(0).ru_maxrss,
        "child_rss_kib": resource.getrusage(-1).ru_maxrss,
        "rows": rows,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("iso", choices=CASES)
    parser.add_argument(
        "mode",
        choices=(
            "engine",
            "processing",
            "cold",
            "warm",
            "native",
            "production",
            "adaptive",
            "6",
            "4",
        ),
    )
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    result = measure(args.root, args.iso, args.mode)
    args.out.write_text(json.dumps(result, ensure_ascii=False), encoding="utf8")
    print(args.iso, args.mode, len(result["rows"]), result["seconds"], flush=True)
