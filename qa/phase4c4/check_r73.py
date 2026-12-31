"""Offline R7.3 gate. Compare identities before computing any aggregate."""

import csv
import json
import sys
from pathlib import Path

from score_r72 import ISOS, report


def identities(root, mode):
    keys = (
        "iso",
        "result",
        "page",
        "row",
        "column",
        "method",
        "area",
        "header",
        "year",
        "value",
    )
    with (root / "cells.csv").open(encoding="utf8", newline="") as stream:
        return [
            tuple(r[k] for k in keys)
            for r in csv.DictReader(stream)
            if r["mode"] == mode
        ]


def check(q340, q344, destination):
    baseline = identities(destination.parent / "hospitalE1R72", "processing")
    assert baseline and sum(row[1] == "TP" for row in baseline) == 107
    for root, version in [(q340, "3.40.6"), (q344, "3.44.16")]:
        result = destination / version
        report(root, result, "processing", "cold", "warm")
        summaries = json.loads((result / "metrics.json").read_text())
        for s in summaries:
            if s["iso"] in ISOS:
                assert s["qgis"].startswith(version + "-")
            else:
                assert s["expected"] == 109 and s["tp"] >= 107
                assert s["calls"] == 0 if s["mode"] == "warm" else 0 < s["calls"] <= 25
            assert s["duplicates"] == 0
        for mode in ["processing", "cold", "warm"]:
            assert baseline == identities(result, mode), (
                f"Inspect {version} {mode} cell changes"
            )

    with (destination / "international.csv").open(
        "w", encoding="utf8", newline=""
    ) as f:
        reader = json.loads((destination / "international.json").read_text())
        writer = None
        for mode, content in reader.items():
            for iso, metrics in {
                **content["scores"],
                "additional_pair": content["additional_pair"],
            }.items():
                row = {"mode": mode, "iso": iso, **metrics}
                if writer is None:
                    writer = csv.DictWriter(
                        f, fieldnames=list(row), lineterminator="\n"
                    )
                    writer.writeheader()
                writer.writerow(row)


if __name__ == "__main__":
    check(*map(Path, sys.argv[1:]))
