"""Summarise unchanged B scoring windows. Outside-window predictions are unjudged."""

import csv
import json
import sys
from pathlib import Path


def summary(root):
    writer = csv.writer(sys.stdout, lineterminator="\n")
    keys = [
        "tp",
        "fp",
        "fn",
        "correct_with_year",
        "unlabelled_same_page",
        "other_pages",
        "quarantine_cells",
        "seconds",
        "cpu_seconds",
    ]
    writer.writerow(
        ["cohort", *keys, "max_rss_kib", "max_child_kib", "worker_documents"]
    )
    for cohort, mode, n in [
        ("orig", "intelligent", 9),
        ("pix", "ai_pixels", 9),
        ("adpix", "adaptive", 9),
        ("light", "adaptive", 3),
        ("adhold", "adaptive", 3),
    ]:
        data = [
            json.loads((root / cohort / f"{mode}{i}.json").read_text(encoding="utf8"))
            for i in range(n)
        ]
        writer.writerow(
            [
                cohort,
                *[
                    round(
                        sum(
                            len(d[k]) if isinstance(d[k], list) else d[k] for d in data
                        ),
                        3,
                    )
                    for k in keys
                ],
                max(d["rss_kib"] for d in data),
                max(d["child_kib"] for d in data),
                sum(any("worker" in e for e in d["diagnostics"]) for d in data),
            ]
        )


if __name__ == "__main__":
    summary(Path(sys.argv[1]))
