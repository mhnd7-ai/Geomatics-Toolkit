"""Reconcile the saved evidence without a network request. Run with PYTHONPATH=."""

import csv
import json
from collections import Counter
from pathlib import Path

from scripts.hospital_review import review
from survey_tools.hospital_engine import SOURCES, baseline
from survey_tools.stat_offices import INDIRECT, OFFICES

ROOT = Path(__file__).resolve().parents[2] / "docs/phase4"
OUT = ROOT / "hospitalD"


def audit():
    data = json.loads((OUT / "report/hospital.json").read_bytes())
    seed, _, _ = baseline(ROOT / "hospitalC/matrix")
    current = {x["iso3"]: x for x in data["countries"]}
    assert len(data["countries"]) == 195 and seed.keys() == current.keys()
    stages = {}
    for path in (
        "hospitals827/hospitals.csv",
        "hospitalA/matrix/hospital_matrix.csv",
        "hospitalB/matrix/hospital_matrix.csv",
        "hospitalC/matrix/hospital_matrix.csv",
    ):
        with (ROOT / path).open(encoding="utf-8-sig") as stream:
            before = [x for x in csv.DictReader(stream) if x["hospitals"]]
        for old in before:
            row = current[old["iso3"]]
            assert str(row["hospitals"]) == old["hospitals"]
            assert (
                str(row["observation_year"] or row["publication_only"]) == old["year"]
            )
        stages[path] = len(before)
    checks = data["sources"]
    assert {x["source"] for x in checks} == set(SOURCES)
    checked = {iso for x in checks if x["state"] == "live" for iso in x["verified"]}
    records = []
    for iso, r in seed.items():
        x = current[iso]
        assert (x["last_verified"] is not None) == (iso in checked)
        note = json.loads(
            (ROOT / "hospitalB/countries" / (iso + ".json")).read_bytes()
        )["decision_note"]
        records.append(
            {
                "iso3": iso,
                "country": x["country"],
                "decision": review(r),
                "status": x["status"],
                "value": x["hospitals"],
                "year": x["observation_year"],
                "older_than_five": x["old"],
                "publication_only": x["publication_only"],
                "checked": iso in checked,
                "publisher": x["publisher"],
                "url": x["source_url"],
                "gap_evidence": note if x["hospitals"] is None else "",
                "directory": r["office"] or r["alternative"],
            }
        )
    result = {
        "previous": stages,
        "scope": len(current),
        "values": sum(x["value"] is not None for x in records),
        "decisions": Counter(x["decision"] for x in records),
        "states": data["summary"],
        "old": sum(x["older_than_five"] for x in records),
        "live_matches": len(checked),
        "checks": Counter(x["state"] for x in checks),
        "live_with_national": sum(
            x["state"] == "live" and bool(x["national"]) for x in checks
        ),
        "offices": len(current.keys() & OFFICES.keys()),
        "context": len(current.keys() & INDIRECT.keys()),
        "regions": Counter(x["iso3"] for x in data["regional"]),
    }
    with (OUT / "audit.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=records[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)
    (OUT / "audit.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf8"
    )
    print(result)


if __name__ == "__main__":
    audit()
