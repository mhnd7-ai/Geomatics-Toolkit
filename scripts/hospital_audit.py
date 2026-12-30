"""Run the hospital-only refresh outside QGIS. Never overwrite a prior export."""

import argparse
import csv
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from survey_tools.coverage_refresh import ledger, update
from survey_tools.stat_offices import OFFICES


def audit(root, output, offline=False):
    if output.exists():
        raise FileExistsError(output)
    root.mkdir(exist_ok=True, parents=True)
    result = update(
        root, root / "cache", lambda: None, metric="hospitals", offline=offline
    )
    base = (
        Path(__file__).resolve().parents[1] / "docs/phase4/services827h/services195.csv"
    )
    receipts = {}
    for phase in "fgh":
        path = base.parents[1] / ("services827" + phase) / "sources.json"
        receipts.update(json.loads(path.read_text(encoding="utf-8")))
    with base.open(encoding="utf-8-sig") as stream:
        rows = {
            r["iso3"]: {
                "iso3": r["iso3"],
                "country": r["country"],
                "hospitals": r["hospitals"],
                "year": r["hospitals_year"],
                "publisher": r["hospitals_publisher"],
                "scope": r["hospitals_scope"],
                "origin": "H baseline" if r["hospitals"] else "missing",
                "source_url": receipts.get(r["hospitals_publisher"], {}).get("url", ""),
                "evidence": r["hospitals_cache"],
                "definition": receipts.get(r["hospitals_publisher"], {}).get(
                    "locator", ""
                ),
                "office": OFFICES.get(r["iso3"], ""),
            }
            for r in csv.DictReader(stream)
        }
    with ledger(root / "statistics.sqlite") as db:
        for (payload,) in db.execute("SELECT payload FROM current"):
            item = json.loads(payload)
            if item["indicator"] != "hospitals" or item["area"]:
                continue
            old = rows[item["iso3"]]
            year = item["observation_year"]
            if not year or year < int(old["year"] or 0):
                continue
            if str(year) == old["year"] and float(old["hospitals"]) != item["value"]:
                result.setdefault("baseline_conflicts", []).append(item)
                continue
            old.update(
                hospitals=item["value"],
                year=year,
                publisher=item["publisher"],
                scope=item["source_category"],
                origin="accepted ledger",
                source_url=item["source_url"],
                evidence=item["validation_status"],
                definition=item["confidence_evidence"],
            )
    if len(rows) != 195:
        raise ValueError("Incomplete country index")
    gaps = [r for r in rows.values() if r["hospitals"] == ""]
    result.update(covered=len(rows) - len(gaps), missing=len(gaps))
    output.parent.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        stage = Path(tmp) / "report"
        stage.mkdir()
        for filename, records in (("hospitals.csv", rows.values()), ("gaps.csv", gaps)):
            with (stage / filename).open(
                "w", encoding="utf-8-sig", newline=""
            ) as stream:
                writer = csv.DictWriter(
                    stream,
                    fieldnames=next(iter(rows.values())).keys(),
                    lineterminator="\n",
                )
                writer.writeheader()
                writer.writerows(records)
        (stage / "run.json").write_text(
            json.dumps(result, indent=2) + "\n", encoding="utf-8"
        )
        stage.rename(output)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("state", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    report = audit(args.state, args.output, args.offline)
    print(
        report["covered"],
        "covered,",
        report["missing"],
        "missing,",
        len(report["failures"]),
        "retrieval failures",
    )
