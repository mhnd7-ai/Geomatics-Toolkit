"""Inject one damaged checkpoint per document in a disposable copy of a cold profile."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


def identity(run):
    keys = (
        "page",
        "row",
        "column",
        "area",
        "year",
        "header",
        "value",
        "review",
        "sha256",
        "ocr",
    )
    return [[r[k] for k in keys] for r in run["rows"]]


def verify(profile, documents, results, output):
    source = Path(".local/share/survey-tools/hospital-ocr-v1")
    script = Path(__file__).with_name("measure_r72.py")
    report = []
    with TemporaryDirectory() as tmp:
        home = Path(tmp)
        cache = home / source
        shutil.copytree(profile / source, cache)
        for iso in ("EGY", "TZA", "BDI", "STP"):
            before = json.loads((results / f"{iso}-cold.json").read_text())
            page = before["rows"][0]["page"]
            matches = []
            for file in cache.glob("*/review.json"):
                row = json.loads(file.read_bytes().split(b"\n", 1)[1])[1][0]
                if (row["document_sha256"], row["page_number"]) == (
                    before["sha"],
                    page,
                ):
                    matches.append(file)
            (damaged,) = matches
            damaged.write_bytes(b"truncated")
            for mode in ("cold", "warm"):
                path = home / "result.json"
                subprocess.run(
                    [sys.executable, str(script), str(documents), iso, mode, str(path)],
                    check=True,
                    env={**os.environ, "HOME": tmp},
                    timeout=600,
                )
                run = json.loads(path.read_text())
                assert identity(run) == identity(before)
                assert (
                    run["calls"] == (before["calls"] if iso != "EGY" else 4)
                    if mode == "cold"
                    else run["calls"] == 0
                )
                report.append(
                    {
                        "iso": iso,
                        "damaged_page": page,
                        "comparison": "identical including boxes and review status",
                        **{k: v for k, v in run.items() if k != "rows"},
                    }
                )
    output.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    verify(*map(Path, sys.argv[1:]))
