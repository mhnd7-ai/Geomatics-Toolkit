"""Offline comparison only. D now serves as development data. No production imports."""

import csv
import json
import sys
import unicodedata
from collections import Counter
from pathlib import Path

BASE = Path(__file__).resolve().parents[2] / "docs/phase4/hospitalE1R731D"
FILES = ["IND", "JPN", "ESP", "DEB", "MEX", "IRL", "AUS", "scanIND", "scanAUS"]
LABELS = {
    "AB-PMJAY panel total/private": [
        "Hospitals AB-PMJAY total",
        "Hospitals AB-PMJAY private",
    ],
    "public SNS/private/total": [
        "Hospitales Públicos-SNS",
        "Hospitales Privados",
        "Hospitales TOTAL",
    ],
    "all/psychiatric/general": ["病院", "精神科病院", "一般病院"],
    "all": ["Krankenhäuser"],
    "public": ["public hospitals"],
    "private": ["private hospitals"],
    "HIPE public acute": ["public acute hospitals HIPE"],
}


def key(s):
    return "".join(
        c for c in unicodedata.normalize("NFC", s).casefold() if c.isalnum() or c == "&"
    )


def refs(name):
    with (BASE / "labels.tsv").open(encoding="utf8") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            if r["file"] != name.removeprefix("scan"):
                continue
            scope = r["scope"]
            headers = (
                [
                    "Government hospitals " + x.replace("combined", "total")
                    for x in scope[4:].split("/")
                ]
                if scope.startswith("gov ")
                else LABELS[scope]
            )
            for h, n in zip(headers, r["counts"].split(), strict=True):
                year = r["period"]
                yield (
                    int(r["page"]),
                    int(n),
                    year[:4] if len(year) == 10 else year,
                    key(r["area"]),
                    h,
                )


def pred(x):
    a = x["area"]
    if x["iso3"] == "ESP":
        a = "Spain" if a == "TOTAL" and x["scope"] == "national" else a.split(",")[0]
    if not a and x["scope"] in ("national", "national panel"):
        a = {"IND": "India", "JPN": "Japan"}.get(x["iso3"], "")
    h = (
        x["header"]
        if x["unit"] == "hospitals" and x["indicator"] == "hospital"
        else "?"
    )
    if h != "?":
        sector = (
            "government"
            if h.startswith(("public ", "Government hospitals", "Hospitales Públicos"))
            else "private"
            if "private" in h or h == "Hospitales Privados"
            else "unspecified"
        )
        if sector != x["category"]:
            h = "?"
    t = str(x["year"] or x["reference_year"] or "").replace("–", "-")
    return x["page"], x["value"], t, key(a), h


def hits(a, b, dims):
    def project(rows):
        return Counter(tuple(x[i] for i in dims) for x in rows)

    return sum((project(a) & project(b)).values())


def summarize(run):
    name = run["name"]
    expected = list(refs(name))
    rows = run["rows"]
    assert all(
        r["review"] == "required"
        and r["sha256"] == run["sha"]
        and r["iso3"] == run["iso"]
        for r in rows
    )
    data = list(map(pred, rows))
    valid = [pred(r) for r in rows if not r.get("quarantine")]
    dims = {
        "numeric": [0, 1],
        "temporal": [0, 1, 2],
        "geographic": [0, 1, 3],
        "semantic": [0, 1, 4],
        "joint_raw": range(5),
    }
    tp = hits(expected, valid, range(5))
    return dict(
        document=name,
        refs=len(expected),
        outputs=len(rows),
        **{k: hits(expected, data, d) for k, d in dims.items()},
        tp=tp,
        fp=len(rows) - tp,
        fn=len(expected) - tp,
        quarantined=len(rows) - len(valid),
        outside_page=sum(x[0] not in {r[0] for r in expected} for x in data),
        scalar_year=hits(
            [(p, n, t[:4]) for p, n, t, _, _ in expected],
            [
                (p, n, str(r["year"]))
                for (p, n, *_), r in zip(data, rows, strict=True)
                if r["year"]
            ],
            range(3),
        ),
        model_rows=sum(bool(x.get("models")) for x in rows),
        error=bool(run["error"]),
        seconds=run["elapsed"],
        cpu=run["cpu"],
        parent_kib=run["rss"],
        child_kib=run["child"],
    )


def main(root, out):
    out.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((BASE / "blind.json").read_text())
    summary = []
    cols = [
        "page",
        "value",
        "year",
        "reference_year",
        "period_text",
        "area",
        "header",
        "scope",
        "unit",
        "indicator",
        "review",
        "method",
        "iso3",
        "sha256",
        "cell_box",
        "quarantine",
        "category",
    ]
    for v in ("340", "344"):
        for m in ("light", "ai"):
            evidence = []
            saved = root / f"{v}-{m}.json"
            batch = (
                json.loads(saved.read_bytes())
                if saved.exists()
                else [
                    json.loads((root / v / m / (name + ".json")).read_bytes())
                    for name in FILES
                ]
            )
            for name, run in zip(FILES, batch, strict=True):
                assert run["name"] == name and run["iso"] == manifest[name][0]
                if not name.startswith("scan"):
                    assert run["sha"] == manifest[name][2]
                assert (
                    run["qgis"]
                    == {"340": "3.40.6-Bratislava", "344": "3.44.16-Solothurn"}[v]
                    or run["error"]
                )
                summary.append(dict(version=v, mode=m, **summarize(run)))
                for i, r in enumerate(run["rows"]):
                    run["rows"][i] = {c: r.get(c) for c in cols} | {
                        "models": bool(r.get("models"))
                    }
                evidence.append(run)
            (out / f"{v}-{m}.json").write_text(
                json.dumps(evidence, ensure_ascii=False, indent=1) + "\n",
                encoding="utf8",
            )
    with (out / "scores.csv").open("w", newline="", encoding="utf8") as f:
        w = csv.DictWriter(f, fieldnames=list(summary[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(summary)
    totals = []
    for v in ("340", "344"):
        for m in ("light", "ai"):
            for scan in [False, True]:
                rows = [
                    x
                    for x in summary
                    if x["version"] == v
                    and x["mode"] == m
                    and x["document"].startswith("scan") == scan
                ]
                sums = {k: sum(x[k] for x in rows) for k in list(rows[0])[3:]}
                assert sums["refs"] == (112 if scan else 186)
                for k in ("parent_kib", "child_kib"):
                    sums[k] = max(x[k] for x in rows)
                sums.update(
                    precision=sums["tp"] / sums["outputs"] if sums["outputs"] else None,
                    recall=sums["tp"] / sums["refs"],
                    f1=2 * sums["tp"] / (sums["refs"] + sums["outputs"]),
                )
                totals.append(dict(version=v, mode=m, scan=scan, **sums))
                print(v, m, scan, *list(sums.values())[:12])
    (out / "totals.json").write_text(json.dumps(totals, indent=2) + "\n")


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
