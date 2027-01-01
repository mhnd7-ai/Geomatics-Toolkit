"""Offline only, after all predictions. No labels in the runner."""

import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from unittest.mock import patch

import detection_r731 as old
from measure_r72 import CASES
from score_r72 import ISOS, score


def load(file):
    return json.loads(file.read_bytes())


def write(file, rows):
    with file.open("w", encoding="utf8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def metrics(tp, fp, fn):
    return {
        "precision": tp / (tp + fp) if tp + fp else None,
        "recall": tp / (tp + fn) if tp + fn else None,
        "f1": 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else None,
    }


def aggregate(rows):
    groups = defaultdict(list)
    for row in rows:
        for k in ("ALL", "iso:" + row["iso"], "language:" + row["language"]):
            groups[row["set"], row["version"], row["mode"], k].append(row)
    out = []
    for (name, v, mode, k), items in sorted(groups.items()):
        totals = {
            f: sum(r[f] for r in items)
            for f in (
                "tp",
                "fp",
                "fn",
                "dated",
                "outside",
                "duplicates",
                "documents_with_models",
                "elapsed",
                "cpu",
                "manual",
            )
        }
        sums = metrics(*(totals[k] for k in ("tp", "fp", "fn")))
        macro = {}
        for m in sums:
            values = [x[m] for x in items if x[m] is not None]
            macro["macro_" + m] = sum(values) / len(values) if values else None
            macro[m + "_n"] = len(values)
        out.append(
            dict(
                set=name,
                version=v,
                mode=mode,
                group=k,
                documents=len(items),
                **totals,
                **sums,
                **macro,
                manual_rate=totals["manual"] / len(items),
                peak_parent=max(x["rss"] for x in items),
                peak_child=max(x["child"] for x in items),
            )
        )
    return out


def evaluate(folder):
    manifest = load(folder / "blind.json")
    languages = {
        line.split()[0]: line.split()[1]
        for line in (folder / "corpus.tsv").read_text().splitlines()
    }
    labels = defaultdict(list)
    with (folder / "labels.tsv").open(encoding="utf8") as stream:
        for item in csv.DictReader(stream, delimiter="\t"):
            for n in item["counts"].split():
                labels[item["file"]].append((int(item["page"]), int(n)))
    results = []
    historical = []

    def add(
        name,
        version,
        mode,
        key,
        iso,
        language,
        run,
        tp,
        fp,
        fn,
        dated,
        outside,
        dupes,
        models,
    ):
        results.append(
            dict(
                set=name,
                version=version,
                mode=mode,
                key=key,
                iso=iso,
                language=language,
                tp=tp,
                fp=fp,
                fn=fn,
                dated=dated,
                outside=outside,
                duplicates=dupes,
                documents_with_models=models,
                elapsed=run["elapsed"],
                cpu=run["cpu"],
                rss=run["rss"],
                child=run["child"],
                manual=int(bool(fn or fp or outside or tp)),
                **metrics(tp, fp, fn),
            )
        )

    for v, m in [("direct", "text")] + [
        (v, m) for v in ("340", "344") for m in ("ai", "light")
    ]:
        root = folder / "runs" / m if v == "direct" else folder / "runs" / v / m
        for k, lang in languages.items():
            run = load(root / (k + ".json"))
            assert run["sha"] == manifest[k][2]
            rows = run["rows"]
            assert all(x["review"] == "required" for x in rows)
            # Full manual adjudication in adjudication.tsv. Abort on unseen prediction.
            reviewed = Counter(
                (int(x["page"]), int(x["value"]))
                for x in csv.DictReader(
                    (folder / "adjudication.tsv").open(), delimiter="\t"
                )
                if x["file"] == k
            )
            assert Counter((r["page"], r["value"]) for r in rows) == reviewed, (k, v, m)
            assert not {r["page"] for r in rows}.intersection(p for p, _ in labels[k])
            add(
                "fresh" if labels[k] else "control",
                v,
                m,
                k,
                run["iso"],
                lang,
                run,
                0,
                len(rows),
                len(labels[k]),
                0,
                0,
                len(rows) - len({(r["page"], tuple(r["cell_box"])) for r in rows}),
                int(any(r.get("models") for r in rows)),
            )
        if v == "direct":
            continue
        for cohort, n in [("pix", 9), ("hold", 3)]:
            docs = load(folder.parent / "hospitalE1R731B" / cohort / "manifest.json")
            for i in range(n):
                k = cohort + str(i)
                run = load(root / (k + ".json"))
                doc = docs[i]
                assert doc["sha256"] == run["sha"]
                rows = run["rows"]
                assert all(
                    x["review"] == "required" and x["method"].startswith("ocr")
                    for x in rows
                )
                with (
                    patch.object(old, "detect", return_value={"rows": rows}),
                    patch.object(old, "root", Path(sys.argv[2]) / cohort, create=True),
                ):
                    result = old.evaluate(doc, m)
                add(
                    cohort,
                    v,
                    m,
                    k,
                    run["iso"],
                    (
                        [
                            "en",
                            "en+ar",
                            "en+ar",
                            "fr",
                            "fr+ar",
                            "fr",
                            "fr",
                            "en+ar",
                            "ar",
                        ][i]
                        if cohort == "pix"
                        else "en"
                    ),
                    run,
                    result["tp"],
                    result["fp"],
                    result["fn"],
                    result["correct_with_year"],
                    result["unlabelled_same_page"] + result["other_pages"],
                    len(rows) - len({(r["page"], tuple(r["cell_box"])) for r in rows}),
                    int(any(r.get("models") for r in rows)),
                )
        for iso in ISOS:
            runs = [(p, load(root / f"{iso}{p}.json")) for p in CASES[iso][0]]
            data = {
                "rows": [dict(r, page=p) for p, d in runs for r in d["rows"]],
                "seconds": sum(d["elapsed"] for p, d in runs),
                "rss_kib": max(d["rss"] for p, d in runs),
                "child_rss_kib": max(d["child"] for p, d in runs),
                "calls": None,
                "qgis": v,
                "opencv": None,
                "sha": "see blind.json",
            }
            historical.append(score(iso, m, data, []))
    write(folder / "documents.csv", results)
    summary = aggregate(results)
    write(folder / "summary.csv", summary)
    write(folder / "legacy-images.csv", historical)
    (folder / "summary.json").write_text(
        json.dumps([r for r in summary if r["group"] == "ALL"], indent=2)
    )


if __name__ == "__main__":
    evaluate(Path(sys.argv[1]))
