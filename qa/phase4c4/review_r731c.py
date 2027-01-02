"""Reinspect the 682 open cells on original native page geometry."""

import csv
import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

from survey_tools.hospital_discovery import inventory
from survey_tools.hospital_repair import group_hints
from survey_tools.hospital_semantics import terms

src, base, out = map(Path, sys.argv[1:])
refs = json.loads((base.parent / "hospitalE1R73/references.json").read_text())
groups = defaultdict(list)
for i, row in enumerate(csv.DictReader((base / "review.csv").open(encoding="utf8"))):
    if row["status"] in ("ambiguous", "unverified"):
        groups[row["file"], int(row["page"])].append(
            dict(row, cell_box=json.loads(row["cell_box"]), review_id=i + 1)
        )
counts = Counter()
with out.open("w", encoding="utf8") as f:
    for (file, page), rows in groups.items():
        path = src / file
        assert hashlib.sha256(path.read_bytes()).hexdigest() == next(
            d["sha256"] for d in refs if d["file"] == file
        )
        _, _, words, _ = next(inventory(path, page, page, False))
        group_hints(words, rows)
        for row in rows:
            label = terms(row["area"] + " " + row["header"])
            reason = (
                "bed context"
                if "سرير" in label or "سرير" in label[::-1]
                else "competing subcolumn"
                if row.get("quarantine")
                else "period hint"
                if "proposed_period" in row
                else "place or sector unresolved"
                if row["raw_year"]
                else "insufficient context"
            )
            counts[reason] += 1
            print(
                json.dumps(
                    dict(row, reason=reason, review="required"), ensure_ascii=False
                ),
                file=f,
            )
print(counts)
assert sum(counts.values()) == 682
