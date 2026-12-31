"""Aggregate disjoint documents within each split only."""

import csv
import json
import sys
from pathlib import Path


def summarize(root):
    out = []
    for split, n in [("pix", 9), ("r73", 9), ("hold", 3)]:
        for method in (
            ["intelligent"]
            if split == "r73"
            else ["local_pixels", "ocr-clean-tesseract", "ocr-ppocr", "ai_pixels"]
        ):
            items = [
                json.loads((root / split / f"{method}{i}.json").read_text())
                for i in range(n)
            ]
            for group in (
                sorted({r["iso"] for r in items})
                + ["ALL"]
                + (["additional22"] if split != "hold" else [])
            ):
                chosen = (
                    items[7:]
                    if group == "additional22"
                    else [r for r in items if group == "ALL" or r["iso"] == group]
                )
                tp, fp, fn, dated, other = [
                    sum(r[k] for r in chosen)
                    for k in (
                        "tp",
                        "fp",
                        "fn",
                        "correct_with_year",
                        "unlabelled_same_page",
                    )
                ]
                shared = method.startswith("ocr-")
                out.append(
                    [
                        split,
                        method,
                        group,
                        tp,
                        fp,
                        fn,
                        round(tp / (tp + fp), 5) if tp + fp else "",
                        round(tp / (tp + fn), 5),
                        round(2 * tp / (2 * tp + fp + fn), 5),
                        dated,
                        other + sum(r["other_pages"] for r in chosen),
                        sum(not r["tp"] for r in chosen),
                        *(
                            [""] * 4
                            if shared
                            else [
                                round(sum(r[k] for r in chosen), 3)
                                for k in ("seconds", "cpu_seconds")
                            ]
                            + [
                                max(r[k] for r in chosen)
                                for k in ("rss_kib", "child_kib")
                            ]
                        ),
                    ]
                )
    with (root / "summary.csv").open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(
            ["split", "mode", "group", "tp", "fp", "fn", "precision", "recall", "f1", "with_year", "outside", "zero_hit_documents", "seconds", "cpu_seconds", "peak_parent_KiB", "peak_child_KiB"]
        )
        w.writerows(out)


if __name__ == "__main__":
    summarize(Path(sys.argv[1]))
