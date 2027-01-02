"""Inject exactly one timeout per publication, then actually run Tesseract offline."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

from survey_tools import ocr_windows


def trial(doc, root):
    pdf = root / doc["file"]
    assert hashlib.sha256(pdf.read_bytes()).hexdigest() == doc["sha256"]
    original = ocr_windows.run_tesseract
    attempts = 0

    def fail_once(*args):
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise subprocess.TimeoutExpired("tesseract", 120)
        return original(*args)

    args = (pdf, doc["page"], doc["windows"][:1], doc["lang"])
    options = {"rotate_ccw": doc.get("rotate_ccw", False)}
    control, _ = ocr_windows.read_windows(*args, **options)
    with patch.object(ocr_windows, "run_tesseract", fail_once):
        rows, events = ocr_windows.read_windows(*args, **options)
    assert (
        rows == control and attempts >= 2 and [e["event"] for e in events] == ["retry"]
    )
    return {
        "iso": doc["iso"],
        "file": doc["file"],
        "page": doc["page"],
        "fault": "synthetic first timeout",
        "recovered_identical_first_strip": True,
        "events": events,
        "real_passes": attempts - 1,
    }


if __name__ == "__main__":
    root, manifest = map(Path, sys.argv[1:])
    evidence = [trial(doc, root) for doc in json.loads(manifest.read_text())]
    (manifest.parent / "timeouts.json").write_text(
        json.dumps(evidence, indent=2) + "\n"
    )
    print(len(evidence), "timeout recoveries")
