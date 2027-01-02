"""Local CAPMAS diagnostic. Instrument real OCR calls without substituting results."""

import argparse
import json
import subprocess
import time
from collections import Counter
from pathlib import Path
from unittest.mock import patch

from survey_tools.capmas_health_2024 import SOURCE
from survey_tools.hospital_extract import extract_file
from survey_tools.hospital_inputs import fingerprint
from survey_tools.ocr_engine import CV2_AVAILABLE, OCREngine


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path, help=SOURCE["url"].replace("%", "%%"))
    path = parser.parse_args().pdf
    digest = fingerprint(path, lambda: None)
    if digest != SOURCE["sha256"]:
        raise ValueError("Unexpected CAPMAS edition")
    calls = Counter()
    candidates = []
    run = subprocess.run
    extract = OCREngine.extract_candidates

    def count(cmd, *args, **kwargs):
        calls[Path(cmd[0]).name] += 1
        return run(cmd, *args, **kwargs)

    def trace(*args, **kwargs):
        items = extract(*args, **kwargs)
        candidates.extend(items)
        return items

    start = time.monotonic()
    with (
        patch.object(subprocess, "run", count),
        patch.object(OCREngine, "extract_candidates", trace),
    ):
        rows = list(
            extract_file(
                path,
                iso3="EGY",
                source=SOURCE["url"],
                pages=[30, 96, 97],
                year=2024,
                language="eng+ara",
                ocr="enhanced",
            )
        )
    routed = [
        (r["page"], r["table"], r["row"], r["column"], r["area"], r["raw"], r["method"])
        for r in rows
    ]
    expected = [
        (
            c.page_number,
            c.table_number,
            c.row_number,
            c.column_number,
            c.administrative_area,
            c.original_raw_text,
            "ocr-" + c.ocr_engine,
        )
        for c in candidates
    ]
    print(
        json.dumps(
            {
                "sha256": digest,
                "opencv": CV2_AVAILABLE,
                "elapsed_s": round(time.monotonic() - start, 2),
                "calls": calls,
                "candidates": len(candidates),
                "pages": Counter(c.page_number for c in candidates),
                "outputs": len(rows),
                "methods": Counter(r["method"] for r in rows),
                "missing_or_invalid_count": sum(r["value"] is None for r in rows),
                "same_order_and_identity": routed == expected,
            },
            indent=2,
        ),
        flush=True,
    )
    assert expected and routed == expected and not calls["pdftotext"]
    assert all(r["review"] == "required" and r["sha256"] == digest for r in rows)


if __name__ == "__main__":
    main()
