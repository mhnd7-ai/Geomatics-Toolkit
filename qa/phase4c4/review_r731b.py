"""Audit historical R731A discovery output. Page judgements are QA-only."""

import csv
import json
import sys
from collections import Counter
from hashlib import sha256
from pathlib import Path

from detection_r731 import detect


def classify(i, r):
    p = r["page"]
    if i == 8:
        if p == 140 or (p == 86 and "رسأ" in r["header"]):
            return (
                "irrelevant",
                "Bed-count phrase in prose, not a supported hospital column",
            )
        if p in (115, 116, 119):
            return (
                "verified relevant",
                "Hospital column in dated sector series, not all sectors",
            )
        if p in (134, 135, 136, 137, 144, 145, 146, 153, 154, 159, 160):
            return "ambiguous", "Multiple sector or time columns, verify span and scope"
        return "unverified", "Narrative or unresolved local alignment"
    if i == 7:
        if p == 185 and r["year"] and r["rule"] == "ownership":
            return "verified relevant", "Other ownership series in same table"
        return "ambiguous", "Multi-country compendium, neither ISO nor header inherited"
    if i == 4 and r["area"] and r["year"]:
        return "verified relevant", "Dated regional hospital columns outside total"
    if i == 3 and "hôpitaux" in r["header"].lower():
        return "verified relevant", "Explicit hospital heading outside labelled series"
    return "unverified", "Check against original before use"


if __name__ == "__main__":
    root, manifest, output = map(Path, sys.argv[1:4])
    counts = Counter()
    with output.open("w", newline="", encoding="utf8") as stream:
        cols = [
            "file",
            "page",
            "row",
            "column",
            "cell_box",
            "header",
            "area",
            "raw",
            "raw_year",
            "status",
            "reason",
        ]
        writer = csv.DictWriter(stream, fieldnames=cols, lineterminator="\n")
        writer.writeheader()
        for i, d in enumerate(json.loads(manifest.read_text())):
            path = root / d["file"]
            assert sha256(path.read_bytes()).hexdigest() == d["sha256"]
            if len(sys.argv) > 4:
                rows = json.loads((Path(sys.argv[4]) / f"old{i}.json").read_text())
            else:
                rows = detect(path, d["iso"], d["url"], d["lang"], "discover")["rows"]
            seen = set()
            for r in rows:
                a, b, c, e = r["cell_box"]
                if r["page"] == d["page"] and any(
                    l <= (a + c) / 2 <= x and t <= (b + e) / 2 <= y
                    for l, t, x, y in d["windows"]
                ):
                    continue
                status, reason = classify(i, r)
                key = r["page"], tuple(r["cell_box"]), r["raw"]
                if key in seen:
                    status, reason = (
                        "duplicate",
                        "Identical document page box and value",
                    )
                seen.add(key)
                counts[status] += 1
                row = dict(r, file=d["file"], status=status, reason=reason)
                writer.writerow(
                    {
                        k: ("'" if str(row[k]).startswith(("=", "+", "-", "@")) else "")
                        + str(row[k])
                        for k in cols
                    }
                )
    print(counts)
