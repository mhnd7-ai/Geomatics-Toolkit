"""Strip every page, then run blind. Label windows are applied only after both reads."""

import hashlib
import json
import resource
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

import detection_r731 as score
from raster_r731b import raster

from survey_tools.hospital_extract import extract_file
from survey_tools.hospital_state import usage
from survey_tools.ocr_engine import pdf_length


def trial(doc, src, out):
    path = src / doc["file"]
    assert hashlib.sha256(path.read_bytes()).hexdigest() == doc["sha256"]
    with tempfile.TemporaryDirectory() as tmp:
        directory = Path(tmp)
        pages = []
        for i in range(1, pdf_length(path) + 1):
            f = directory / f"{i}.pdf"
            raster(path, i, f)
            pages.append(f)
        full = directory / path.name
        subprocess.run(["pdfunite", *pages, full], check=True)
        assert not subprocess.check_output(["pdftotext", full, "-"]).strip()
        results = []
        for _ in range(2):
            events = []
            start = time.monotonic()
            rows = list(
                extract_file(
                    full,
                    source=doc["url"],
                    iso3=doc["iso"],
                    ocr="adaptive",
                    cache_dir=directory / "cache",
                    diagnostic=events.append,
                )
            )
            assert all(
                r["method"].startswith("ocr") and r["review"] == "required"
                for r in rows
            )
            results.append(
                {
                    "seconds": time.monotonic() - start,
                    "events": [e["event"] for e in events],
                    "pages": sorted({r["page"] for r in rows}),
                    "values": [r["value"] for r in rows],
                    "cache": usage(directory / "cache"),
                }
            )
        assert results[0]["values"] == results[1]["values"]
        score.root = directory
        with patch.object(score, "detect", return_value={"rows": rows}):
            item = score.evaluate(
                dict(doc, sha256=hashlib.sha256(full.read_bytes()).hexdigest()),
                "adaptive",
            )
        item.update(
            runs=results,
            pages=len(pages),
            target=doc["page"],
            child_kib=resource.getrusage(-1).ru_maxrss,
        )
        (out / (doc["iso"] + ".json")).write_text(
            json.dumps(item, ensure_ascii=False, indent=2) + "\n"
        )
        print(
            item["file"],
            item["tp"],
            item["fp"],
            item["fn"],
            results[0]["pages"],
            flush=True,
        )


if __name__ == "__main__":
    src, manifest, out = map(Path, sys.argv[1:])
    out.mkdir(exist_ok=True)
    for i in (0, 2):
        trial(json.loads(manifest.read_text())[i], src, out)
