"""Reconcile the two frozen audits without altering either ledger."""

import csv
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from survey_tools.coverage_refresh import freshness
from survey_tools.hospital_national import DOCUMENTS, RECORDS, provinces

ROOT = Path(__file__).resolve().parents[1] / "docs/phase4"
BASE = ROOT / "hospitalB"
AS_OF = date(2026, 12, 30)

# Load classifications from configurable file
CLASSIFICATIONS_PATH = ROOT / "hospitalE1" / "classifications.json"
with CLASSIFICATIONS_PATH.open(encoding="utf8") as f:
    CLASSIFICATIONS = json.load(f)

CONFLICT = set(CLASSIFICATIONS["conflict_countries"])
PARTIAL = set(CLASSIFICATIONS["partial_countries"])
SPECIAL_CASES = CLASSIFICATIONS["special_cases"]
PUBLISHER_CLASSIFICATIONS = CLASSIFICATIONS["publisher_classifications"]


def by_iso(path):
    rows = json.loads(path.read_text(encoding="utf8"))
    lookup = {r["iso3"]: r for r in rows}
    if len(rows) != 195 or len(lookup) != 195:
        raise ValueError("Incomplete or duplicate country set")
    return lookup


def compare(old, new):
    if old.keys() != new.keys():
        raise ValueError("Country universe changed")
    for iso, before in old.items():
        row = new[iso]
        if before["hospitals"] != "" and any(
            before[k] != row[k] for k in ("hospitals", "year", "publisher", "scope")
        ):
            raise ValueError("Review required before replacing Hospital A: " + iso)
        if row["hospitals"] != "" and before["hospitals"] == "":
            spec = RECORDS.get(row["publisher"])
            if not spec or spec[:3] != (iso, row["year"], row["hospitals"]):
                raise ValueError("Unreviewed new country: " + iso)


def review(row):
    iso = row["iso3"]
    if row["hospitals"] == "":
        if iso in CONFLICT:
            return "CONFLICT"
        if row["directory_count"] or row["snapshot_count"]:
            return "HISTORICAL"
        return "PARTIAL" if iso in PARTIAL else "UNAVAILABLE"
    if row["status"] == "legacy publication snapshot":
        return "HISTORICAL"
    if row["publisher"] in PUBLISHER_CLASSIFICATIONS:
        return PUBLISHER_CLASSIFICATIONS[row["publisher"]]
    if iso in SPECIAL_CASES:
        return SPECIAL_CASES[iso]["classification"]
    if row["scope"] == "official national statistics":
        return "OFFICIAL_NATIONAL"
    if row["scope"] == "international compilation":
        return "INTERNATIONAL_COMPILATION"
    raise ValueError("Unknown scope")


def export():
    a = by_iso(ROOT / "hospitalA/matrix/hospital_matrix.json")
    b = by_iso(BASE / "matrix/hospital_matrix.json")
    compare(a, b)
    evidence = []
    for iso, row in b.items():
        path = BASE / "countries" / (iso + ".json")
        file = json.loads(path.read_text(encoding="utf8"))
        if file["iso3"] != iso or not file["queries"]:
            raise ValueError("Missing evidence: " + iso)
        year = row["year"] if row["status"] == "annual series" else None
        decision = review(row)
        record = {
            "iso3": iso,
            "country": row["country"],
            "previous": a[iso]["hospitals"],
            "current": row["hospitals"],
            "year": year,
            "classification": decision,
            "source_type": row["scope"],
            "freshness": freshness(year, AS_OF),
            "publisher": row["publisher"],
            "url": row["source_url"],
            "evidence": "countries/" + path.name,
        }
        evidence.append(record)
        file["review"] = record
        file["accepted_evidence"] = row
        file["document_sha256"] = DOCUMENTS.get(iso)
        if not file["decision_note"]:
            file["decision_note"] = (
                row["definition"]
                or row["snapshot_definition"]
                or row["directory_definition"]
                or row["missing_reason"]
            )
        path.write_text(
            json.dumps(file, indent=2, ensure_ascii=False) + "\n", encoding="utf8"
        )
    with (BASE / "review.csv").open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=evidence[0], lineterminator="\n")
        w.writeheader()
        w.writerows(evidence)
    comparisons = []
    for y, reported in enumerate((149, 176, 246, 278), 2020):
        parts = provinces(y)
        total = sum(x["value"] for x in parts)
        comparisons.append(
            {
                "iso3": "BDI",
                "year": y,
                "table403": reported,
                "table404_sum": total,
                "difference": reported - total,
                "decision": "CONFLICT" if total != reported else "aggregate only",
                "regions": parts,
            }
        )
    (BASE / "reconciliation.json").write_text(
        json.dumps(comparisons, indent=2, ensure_ascii=False) + "\n", encoding="utf8"
    )


if __name__ == "__main__":
    export()
