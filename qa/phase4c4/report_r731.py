"""Compare frozen R7.3 outputs with separate whole-document and selected-page runs."""

import csv
import json
import sys
from pathlib import Path


def stats(rows):
    def total(k):
        return (
            sum(r[k] for r in rows) if all(r.get(k) is not None for r in rows) else None
        )

    tp, fp, fn = (total(k) for k in ("tp", "fp", "fn"))
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": round(tp / (tp + fp), 5) if tp + fp else None,
        "recall": round(tp / (tp + fn), 5),
        "f1": round(2 * tp / (2 * tp + fp + fn), 5),
        "correct_with_year": total("correct_with_year"),
        "pages_checked": total("pages_checked"),
        "outside_same_page": sum(
            r.get("outside", r.get("unlabelled_same_page", 0)) for r in rows
        ),
        "other_pages": total("other_pages"),
        "seconds": round(total("seconds"), 3),
        "rss_kib": max(r["rss_kib"] for r in rows),
        "child_kib": max(r["child_kib"] for r in rows),
    }


def report(before, after, out, *hosts):
    old = json.loads(before.read_text(encoding="utf-8"))
    groups = {method: old[method]["documents"] for method in ("full", "assisted")}
    for mode in ("geometry", "vision", "discover"):
        group = [
            json.loads((after / f"{mode}{i}.json").read_text(encoding="utf-8"))
            for i in range(len(groups["full"]))
        ]
        assert [(r["file"], r["tp"] + r["fn"]) for r in group] == [
            (r["file"], r["tp"] + r["fn"]) for r in groups["full"]
        ]
        groups[mode] = group
    for host in hosts:
        runs = [
            json.loads((host / f"registered{i}.json").read_text(encoding="utf-8"))
            for i in range(len(groups["full"]))
        ]
        versions = {r["inventory"]["version"] for r in runs}
        assert len(versions) == 1
        name = "registered-" + versions.pop()
        assert name not in groups
        for r, baseline in zip(runs, groups["discover"]):
            assert r["file"] == baseline["file"]
            r["same_labelled_values_and_years"] = [
                (m["value"], m["year"]) for m in r["matches"]
            ] == [(m["value"], m["year"]) for m in baseline["matches"]]
        groups[name] = runs
    with (out / "summary.csv").open("w", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["mode", "country", "document", *stats(groups["full"])])
        for mode, rows in groups.items():
            for r in rows:
                writer.writerow([mode, r["iso"], r["file"], *stats([r]).values()])
            for country in sorted({r["iso"] for r in rows}):
                writer.writerow(
                    [
                        mode,
                        country,
                        "ALL",
                        *stats([r for r in rows if r["iso"] == country]).values(),
                    ]
                )
            writer.writerow([mode, "ALL", "ALL", *stats(rows).values()])
    (out / "results.json").write_text(
        json.dumps(groups, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    report(*map(Path, sys.argv[1:]))
