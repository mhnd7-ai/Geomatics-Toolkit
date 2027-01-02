"""Score fixed hospital cells AFTER recognition. Preserve all excluded sector evidence."""

import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path

from hospital_e1r_benchmark import name

from survey_tools.capmas_health_2024 import OBSERVATIONS
from survey_tools.hospital_national import TZA_ROWS

MODES = ("native", "4", "6", "adaptive", "engine", "production", "processing")
ISOS = ("EGY", "TZA", "BDI", "STP")


def reference(iso):
    if iso == "EGY":
        return [
            (s, name(a), v[s])
            for a, v in OBSERVATIONS["governorates"].items()
            for s in ("government", "private")
        ] + [("government", "total", 677), ("private", "total", 1153)]
    if iso == "TZA":
        return [
            ("all", name(a), v)
            for a, v in {
                **TZA_ROWS,
                "Tanzania": 676,
                "Tanzania Mainland": 662,
                "Tanzania Zanzibar": 14,
            }.items()
        ]
    if iso == "BDI":
        return [
            ("national", str(y), v)
            for y, v in enumerate(
                [69, 73, 73, 90, 93, 109, 140, 149, 176, 246, 278], 2013
            )
        ]
    return [("national", str(y), 2) for y in range(2015, 2023)]


def cell(iso, r):
    if iso == "EGY":
        return (
            "government" if r["page"] == 30 else "private",
            name(r["area"]),
            r["value"],
        )
    if iso == "TZA":
        return ("all", name(r["area"]), r["value"])
    if iso == "BDI" and re.search("public|priv|confession", r["header"], re.IGNORECASE):
        return None
    return ("national", str(r["year"]), r["value"])


def score(iso, mode, d, details):
    ref = reference(iso)
    left = Counter(ref)
    seen = []
    hit = []
    for r in d["rows"]:
        k = cell(iso, r)
        result = "unlabelled sector"
        if k is not None:
            seen.append(k)
            result = "FP"
            if left[k]:
                left[k] -= 1
                hit.append(k)
                result = "TP"
        details.append(
            dict(
                iso=iso,
                mode=mode,
                result=result,
                **{
                    s: r.get(s)
                    for s in (
                        "page",
                        "row",
                        "column",
                        "method",
                        "area",
                        "header",
                        "year",
                        "value",
                    )
                },
                validation=json.dumps(
                    r.get("ocr", {}).get("validation", {}), ensure_ascii=False
                ),
            )
        )
    for s, a, v in left.elements():
        details.append(
            {
                "iso": iso,
                "mode": mode,
                "result": "FN",
                "area": a,
                "header": s,
                "value": v,
            }
        )

    def count(f):
        return sum((Counter(map(f, ref)) & Counter(map(f, seen))).values())

    def national(k):
        return k[1] in ("total", "tanzania") or k[0] == "national"

    return {
        "iso": iso,
        "mode": mode,
        "expected": len(ref),
        "tp": len(hit),
        "fp": len(seen) - len(hit),
        "fn": len(ref) - len(hit),
        "raw": len(d["rows"]),
        "unlabelled": len(d["rows"]) - len(seen),
        "duplicates": len(seen) - len(set(seen)),
        "numeric": count(lambda k: (k[0], k[2])),
        "geography": count(lambda k: k[:2]) if iso in ("EGY", "TZA") else 0,
        "geographic_n": len(ref) if iso in ("EGY", "TZA") else 0,
        "national": sum(map(national, hit)),
        "national_n": sum(map(national, ref)),
        "seconds": d["seconds"],
        "rss_kib": d["rss_kib"],
        "child_rss_kib": d["child_rss_kib"],
        "calls": d["calls"],
        "qgis": d["qgis"],
        "opencv": d["opencv"],
        "sha": d["sha"],
    }


def report(root, out, *modes):
    details = []
    summaries = []
    expected = {}
    for mode in modes or MODES:
        batch = []
        for iso in ISOS:
            d = json.loads((root / f"{iso}-{mode}.json").read_text(encoding="utf8"))
            assert d["mode"] == mode and d["iso"] == iso
            if mode in ("engine", "production", "processing", "cold", "warm"):
                identities = [
                    (
                        r["page"],
                        r["row"],
                        r["column"],
                        r["area"],
                        r["header"],
                        r["year"],
                        r["value"],
                        r["method"],
                    )
                    for r in d["rows"]
                ]
                assert identities and expected.setdefault(iso, identities) == identities
            batch.append(score(iso, mode, d, details))
        total = {"iso": "ALL", "mode": mode}
        for k, v in batch[0].items():
            if type(v) in (int, float):
                total[k] = (max if "rss" in k else sum)(r[k] for r in batch)
        assert total["expected"] == 109
        for row in [*batch, total]:
            tp, fp, fn = [row[k] for k in ("tp", "fp", "fn")]
            row.update(
                precision=tp / (tp + fp) if tp + fp else None,
                recall=tp / (tp + fn),
                f1=2 * tp / (2 * tp + fp + fn),
            )
            row["seconds"] = round(row["seconds"], 3)
            summaries.append(row)
        print(
            mode,
            total["tp"],
            total["fp"],
            total["fn"],
            total["seconds"],
            total["calls"],
        )
    out.mkdir(exist_ok=True)
    for file, rows in (("metrics", summaries), ("cells", details)):
        with (out / (file + ".csv")).open("w", newline="", encoding="utf8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
            w.writeheader()
            w.writerows(rows)
    (out / "metrics.json").write_text(
        json.dumps(summaries, indent=2) + "\n", encoding="utf8"
    )


if __name__ == "__main__":
    report(Path(sys.argv[1]), Path(sys.argv[2]), *sys.argv[3:])
