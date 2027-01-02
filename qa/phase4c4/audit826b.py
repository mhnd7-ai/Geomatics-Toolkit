"""PYTHONPATH=. python qa/phase4c4/audit826b.py CACHE NEW_DIRECTORY [--offline]"""

import argparse
import csv
import gzip
import hashlib
import json
from collections import Counter
from pathlib import Path

from survey_tools.coverage_matrix import observations, write_matrix
from survey_tools.coverage_refresh import freshness
from survey_tools.coverage_world import collect
from survey_tools.geo_store import Cache


def key(r):
    return r["iso3"], r["area"], r["indicator"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    dest = args.output
    dest.mkdir()
    base = Path(__file__).resolve().parents[2] / "docs/phase4/coverage826/matrix.csv"
    with base.open(encoding="utf-8-sig") as stream:
        prior = {key(r): r for r in csv.DictReader(stream)}
    history = []
    audit = collect(
        Cache(args.cache, offline=args.offline, download_mb=50, retries=1),
        lambda: None,
        True,
        history=history,
    )
    write_matrix(dest, audit)
    rows = list(observations(audit))
    assert len({key(r) for r in rows}) == len(rows)
    assert {key(r) for r in rows} >= set(prior)
    changes = Counter()
    outdated = Counter()
    for r in rows:
        before = prior.get(key(r), {})
        y = r["observation_year"]
        previous = (
            int(before["observation_year"]) if before.get("observation_year") else None
        )
        if before.get("value") and (r["value"] is None or (y or 0) < (previous or 0)):
            raise ValueError("Regression: " + str(key(r)))
        if r["value"] is not None:
            assert r["sha256"] and r["source_url"] and r["retrieval_date"]
        if y and previous and y > previous:
            changes["modernized"] += 1
        if y and int(audit["as_of"][:4]) - y > 5:
            outdated[r["indicator"]] += 1
        r.update(
            previous_year=previous,
            previous_value=before.get("value") or None,
            previous_publisher=before.get("publisher"),
            age_class=freshness(y),
        )
    with (dest / "years.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(
            [
                "iso3",
                "area",
                "indicator",
                "previous_year",
                "year",
                "age_class",
                "publisher",
            ]
        )
        for r in rows:
            writer.writerow(
                [
                    *key(r),
                    r["previous_year"],
                    r["observation_year"],
                    r["age_class"],
                    r["publisher"],
                ]
            )
    raw = json.dumps(
        rows, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    ).encode()
    (dest / "matrix.json.gz").write_bytes(gzip.compress(raw, mtime=0))
    with (dest / "series.csv").open("w", encoding="utf8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(
            ["iso3", "indicator", "observation_year", "value", "receipt_key"]
        )
        writer.writerows(sorted(history))
    regions = audit.pop("regional")
    countries = audit.pop("countries")
    sources = audit["receipts"]
    audit.update(
        changes=changes,
        older_than_five=outdated,
        series_points=len(history),
        matrix_rows=len(rows),
        matrix_digest=hashlib.sha256(raw).hexdigest(),
        regional_rows=len(regions),
        regional_countries=sorted({r["iso"] for r in regions}),
        outdated_hospitals=[
            r["iso"]
            for r in countries
            if 0 < r.get("hospitals_year", 0) < int(audit["as_of"][:4]) - 5
        ],
        missing_hospitals=[r["iso"] for r in countries if "hospitals" not in r],
        non_hot_routes=[name for name in sources if not name.startswith("HOT ")],
    )
    (dest / "sources.json").write_text(
        json.dumps(audit, indent=2, ensure_ascii=False) + "\n", encoding="utf8"
    )
    print(
        audit["coverage"],
        changes,
        outdated,
        len(sources),
        len(history),
        audit["failures"],
    )


if __name__ == "__main__":
    main()
