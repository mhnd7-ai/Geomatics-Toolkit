"""Compare historical protocols without pooling unlike cohorts or precision denominators."""

import json
import sys
from pathlib import Path
from unittest.mock import patch

import detection_r731 as old
from score_r731d import load, metrics, write


def compare(d, source):
    docs = load(d.parent / "hospitalE1R73/references.json")
    allrows = []
    for run in ("prior", "assist", "native", "full", "340", "344"):
        group = []
        for i, doc in enumerate(docs):
            if run in ("340", "344"):
                data = load(d / "runs" / run / "geometry" / f"dev{i}.json")
                assert data["sha"] == doc["sha256"]
                assert all(
                    r["review"] == "required" and r["method"].startswith("pdf")
                    for r in data["rows"]
                )
                with (
                    patch.object(old, "detect", return_value={"rows": data["rows"]}),
                    patch.object(old, "root", source, create=True),
                ):
                    r = old.evaluate(doc, "geometry")
                r.update(
                    seconds=data["elapsed"],
                    rss_kib=data["rss"],
                    child_kib=data["child"],
                    cpu_seconds=data["cpu"],
                )
            else:
                prefix = {"native": "geometry", "full": "intelligent"}.get(run, "")
                r = load(d / run / f"{prefix}{i}.json")
            item = {
                "protocol": run,
                "iso": doc["iso"],
                "language": doc["lang"],
                "file": doc["file"],
                "tp": r["tp"],
                "fp": r["fp"],
                "fn": r["fn"],
                "dated": r.get("correct_with_year"),
                "outside": r.get(
                    "outside",
                    r.get("other_pages", 0) + r.get("unlabelled_same_page", 0),
                ),
                "seconds": r["seconds"],
                "cpu": r.get("cpu_seconds"),
                "rss": r["rss_kib"],
                "child": r["child_kib"],
            }
            assert item["tp"] + item["fn"] == len(doc["reference"])
            group.append(item)
            allrows.append(item)
        totals = {
            k: sum(x[k] for x in group)
            if all(x[k] is not None for x in group)
            else None
            for k in ("tp", "fp", "fn", "dated", "outside", "seconds", "cpu")
        }
        allrows.append(
            dict(
                protocol=run,
                iso="ALL",
                language="",
                file="",
                **totals,
                rss=max(x["rss"] for x in group),
                child=max(x["child"] for x in group),
            )
        )
        print(run, totals)
    for r in allrows:
        r.update(metrics(r["tp"], r["fp"], r["fn"]))
    write(d / "comparison.csv", allrows)


def profile(d):
    runs = [
        json.loads(line) for line in (d / "profile.jsonl").read_bytes().splitlines()
    ]
    assert len(runs) == 26
    for a, b in zip(runs[::2], runs[1::2]):
        assert a["name"] == b["name"]
        if a["readings"] != b["readings"]:
            print("warm drift", a["name"])
    result = []
    for name in ["pix", "hold", "IND"]:
        for subset, state in [(runs[::2], "cold"), (runs[1::2], "warm")]:
            rows = [r for r in subset if r["name"].startswith(name)]
            result.append(
                {
                    "group": name,
                    "state": state,
                    "wall": sum(r["wall"] for r in rows),
                    "cpu": sum(r["cpu"] for r in rows),
                    "inference": sum(map(len, [r["calls"] for r in rows])),
                    "seconds_in_worker": sum(sum(r["calls"]) for r in rows),
                    "hits": sum(r["hits"] for r in rows),
                    "peak_kib": max(r["rss"] for r in rows),
                    "child": max(r["child"] for r in rows),
                    "file_bytes": rows[-1]["cache"]["file_bytes"],
                }
            )
    write(d / "profile.csv", result)


if __name__ == "__main__":
    compare(*map(Path, sys.argv[1:]))
    profile(Path(sys.argv[1]))
