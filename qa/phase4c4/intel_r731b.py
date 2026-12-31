"""Run once per publication in a fresh Linux process, scoring only after extraction."""

import json
import resource
import sys
from pathlib import Path
from unittest.mock import patch

import detection_r731 as score

from survey_tools.hospital_extract import integer


def cpu():
    return sum(
        r.ru_utime + r.ru_stime for r in (resource.getrusage(0), resource.getrusage(-1))
    )


if __name__ == "__main__":
    root, manifest, out, mode, index = sys.argv[1:]
    score.root = Path(root)
    doc = json.loads(Path(manifest).read_text())[int(index)]
    start = cpu()
    diag = []

    def capture(*a, diagnostic, **kw):
        def record(e):
            diagnostic(e)
            if e["event"] in ("fallback", "models", "script_fallback"):
                diag.append(e)

        yield from extract(*a, diagnostic=record, **kw)

    extract = score.extract_file
    with patch.object(score, "extract_file", capture):
        run = score.detect(
            score.root / doc["file"], doc["iso"], doc["url"], "auto", mode
        )
    run["diagnostics"] = diag
    run["cpu_seconds"] = round(cpu() - start, 3)
    rows = run.pop("rows")
    run["quarantine_cells"] = [r["cell_box"] for r in rows if "quarantine" in r]
    run["structured_cells"] = sum("structure" in r for r in rows)
    run["quarantine"] = sum("quarantine" in r for r in rows)

    def report(method, items):
        with patch.object(score, "detect", return_value=dict(run, rows=items)):
            item = score.evaluate(doc, method)
        if method != mode:
            item["timing_note"] = (
                "Shared hybrid run, not standalone. Includes header assistance."
            )
            item["sources"] = {method: len(items)}
        print(
            method,
            index,
            item["tp"],
            item["fp"],
            item["correct_with_year"],
            item["seconds"],
            flush=True,
        )
        (Path(out) / f"{method}{index}.json").write_text(
            json.dumps(item, ensure_ascii=False, indent=2) + "\n"
        )

    report(mode, rows)
    if mode == "ai_pixels":
        for provider in ("ocr-ppocr", "ocr-clean-tesseract"):
            raw = []
            for r in rows:
                for reading in r["readings"]:
                    if reading["method"] == provider:
                        raw.append(
                            dict(
                                r,
                                **reading,
                                value=integer(reading["raw"], "."),
                                year=reading["observed_year"],
                                calendar=reading["detected_calendar"],
                            )
                        )
            report(provider, raw)
