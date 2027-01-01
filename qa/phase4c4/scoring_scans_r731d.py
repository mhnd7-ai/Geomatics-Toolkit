"""Post-hoc whole publication raster audit. Score required year, never infer it from labels."""

import csv
import sys
from collections import Counter
from pathlib import Path

from score_r731d import load, metrics, write

base = Path(sys.argv[1])
manifest = load(base / "blind.json")
with (base / "labels.tsv").open(encoding="utf8") as f:
    labels = list(csv.DictReader(f, delimiter="\t"))
out = []
for v in ["340", "344"]:
    for mode, folder in [
        ("light_first", base / "scans" / v),
        ("light_repeat", base / "runs" / v / "light"),
        ("ai", base / "runs" / v / "ai"),
    ]:
        for iso in ("IND", "AUS"):
            key = "scan" + iso
            data = load(folder / (key + ".json"))
            assert data["sha"] == manifest[key][2]
            refs = Counter(
                (int(x["page"]), int(n))
                for x in labels
                if x["file"] == iso
                for n in x["counts"].split()
            )
            n = sum(refs.values())
            pages = {p for p, _ in refs}
            rows = data["rows"]
            found = {r["page"] for r in rows}
            numbers = Counter((r["page"], r["value"]) for r in rows)
            assert all(
                r["review"] == "required" and r["method"].startswith("ocr")
                for r in rows
            )
            # No valid page/value/year triple in this run. Require adjudication if it changes.
            dated = {
                (int(x["page"]), int(n), int(x["period"][:4]))
                for x in labels
                if x["file"] == iso
                for n in x["counts"].split()
            }
            assert not any((r["page"], r["value"], r["year"]) in dated for r in rows)
            if mode == "light_repeat":
                first = load(base / "scans" / v / (key + ".json"))
                fields = ["page", "cell_box", "value", "year", "area", "header"]
                assert [[r[k] for k in fields] for r in rows] == [
                    [r[k] for k in fields] for r in first["rows"]
                ]
            out.append(
                {
                    "version": v,
                    "mode": mode,
                    "iso": iso,
                    "relevant_pages": len(pages),
                    "pages_with_output": len(found),
                    "hits": len(found & pages),
                    "page_numeric_upper_bound": sum((numbers & refs).values()),
                    "tp": 0,
                    "fp_for_dated_task": len(rows),
                    "fn": n,
                    **metrics(0, len(rows), n),
                    "duplicate_boxes": len(rows)
                    - len({(r["page"], tuple(r["cell_box"])) for r in rows}),
                    "manual": 1,
                    **{k: data[k] for k in ("elapsed", "cpu", "rss", "child")},
                }
            )
write(base / "scans.csv", out)
