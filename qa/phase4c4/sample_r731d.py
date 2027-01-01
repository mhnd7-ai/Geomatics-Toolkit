"""Diagnostic replay of representative native pages, separate from blind predictions."""

import csv
import hashlib
import json
import sys
from pathlib import Path

from survey_tools.hospital_extract import extract_file

root, manifest, out = map(Path, sys.argv[1:])
docs = json.loads(manifest.read_bytes())
# Each major source stratum. No projections onto the remaining pages.
pages = {3: [172], 4: [89], 7: [185], 8: [115, 140, 144]}
with out.open("w", newline="", encoding="utf8") as f:
    w = csv.writer(f, lineterminator="\n")
    w.writerow(
        ["file", "page", "box", "area", "header", "value", "year", "scope", "review"]
    )
    for i, pp in pages.items():
        d = docs[i]
        p = root / d["file"]
        assert hashlib.sha256(p.read_bytes()).hexdigest() == d["sha256"]
        for r in extract_file(
            p,
            iso3=d["iso"],
            source=d["url"],
            ocr="intelligent",
            pages=pp,
            language="auto",
        ):
            a, b, c, e = r["cell_box"]
            if r["page"] == d["page"] and any(
                l <= (a + c) / 2 <= right and t <= (b + e) / 2 <= bottom
                for l, t, right, bottom in d["windows"]
            ):
                continue
            w.writerow(
                [
                    d["file"],
                    r["page"],
                    r["cell_box"],
                    r["area"],
                    r["header"],
                    r["value"],
                    r["year"],
                    r["scope"],
                    r["review"],
                ]
            )
