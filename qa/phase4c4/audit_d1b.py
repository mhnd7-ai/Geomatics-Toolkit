"""Post-run only. Keep prior predictions, references and new run output immutable."""

import csv
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

from score_d1a import BASE, pred, refs, summarize


def write(path, rows):
    with path.open("w", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def mismatches(source):
    for run in json.loads(source.read_bytes()):
        remaining = Counter(refs(run["name"]))
        for r in run["rows"]:
            y = pred(r)
            if remaining[y] and not r.get("quarantine"):
                remaining[y] -= 1
                continue
            why = r.get("quarantine")
            if run["name"] == "JPN":
                why = "repeated annual series without a second area"
            elif run["name"].endswith("AUS"):
                why = (
                    "missing place in neighbouring statement"
                    if r["header"] == "private hospitals"
                    else "chart axis or publication label"
                )
            elif not why:
                why = (
                    "geographic OCR mismatch"
                    if r["reference_year"] or r["year"]
                    else "unreadable date"
                )
            yield {
                "document": run["name"],
                "page": y[0],
                "area": r["area"],
                "value": y[1],
                "period": y[2],
                "definition": y[4],
                "issue": why,
                "bounds": r["cell_box"],
            }
        for y, n in remaining.items():
            for _ in range(n):
                yield {
                    "document": run["name"],
                    "page": y[0],
                    "area": y[3],
                    "value": y[1],
                    "period": y[2],
                    "definition": y[4],
                    "issue": "FN",
                    "bounds": "",
                }


def sectors(pdf, out):
    """Compare OCR against independently extracted native columns on the same PDF."""
    import hashlib

    digest = hashlib.sha256(pdf.read_bytes()).hexdigest()
    with (out / "q340/metrics.csv").open() as f:
        assert any(digest in line and line.startswith("BDI,") for line in f)
    text = subprocess.check_output(
        ["pdftotext", "-layout", "-f", "127", "-l", "127", str(pdf), "-"], text=True
    )
    years = next(
        line
        for line in text.splitlines()
        if line.strip().startswith("Infrastructures") and "2013" in line
    )
    import re

    anchors = {m[0]: m.end() for m in re.finditer(r"\d{4}", years)}
    actual = []
    with (out / "q340/cells.csv").open(encoding="utf8") as f:
        for r in csv.DictReader(f):
            if r["iso"] != "BDI" or r["result"] != "unlabelled sector":
                continue
            (line,) = [s for s in text.splitlines() if r["header"] in s]
            (token,) = [
                m[0]
                for m in re.finditer(r"\d+", line)
                if abs(m.end() - anchors[r["year"]]) <= 3
            ]
            actual.append(
                {
                    "page": r["page"],
                    "header": r["header"],
                    "year": r["year"],
                    "ocr": r["value"],
                    "native": token,
                    "match": r["value"] == token,
                }
            )
    write(out / "burundi.csv", actual)


def audit(root, out):
    for label, folder in (("prior", Path(str(BASE) + "1A")), ("current", out)):
        errors = list(mismatches(folder / "340-light.json"))
        write(out / (label + "-errors.csv"), errors)
    sectors(root / "BDI.pdf", out)
    usage = []
    for v in ("340", "344"):
        for mode in ("light", "ai"):
            runs = json.loads((out / f"{v}-{mode}.json").read_bytes())
            for scan in [False, True]:
                group = [run for run in runs if run["name"].startswith("scan") == scan]
                scores = [summarize(run) for run in group]
                counts = {
                    k: sum(s[k] for s in scores)
                    for k in [
                        "tp",
                        "fp",
                        "fn",
                        "numeric",
                        "temporal",
                        "geographic",
                        "semantic",
                    ]
                }
                tp, fp, fn = counts["tp"], counts["fp"], counts["fn"]
                usage.append(
                    dict(
                        version=v,
                        mode=mode,
                        scan=scan,
                        **counts,
                        precision=tp / (tp + fp) if tp + fp else None,
                        recall=tp / (tp + fn),
                        f1=2 * tp / (2 * tp + fp + fn),
                        calls=sum(len(r["calls"]) for r in group),
                        inference_seconds=round(sum(sum(r["calls"]) for r in group), 3),
                        elapsed=round(sum(r["elapsed"] for r in group), 3),
                        cpu=round(sum(r["cpu"] for r in group), 3),
                        max_parent_KiB=max(r["rss"] for r in group),
                        max_child_KiB=max(r["child"] for r in group),
                    )
                )
    write(out / "comparison.csv", usage)


if __name__ == "__main__":
    audit(*map(Path, sys.argv[1:]))
