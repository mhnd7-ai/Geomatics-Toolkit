"""From repo root use PYTHONPATH=. python qa/phase4c4/coverage826.py CACHE NEW_FOLDER --reports."""

import argparse
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from survey_tools.coverage_review import leads
from survey_tools.coverage_world import collect, write_report
from survey_tools.geo_store import Cache


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument(
        "--reports",
        action="store_true",
        help="Request one HOT summary per catalogued country",
    )
    parser.add_argument(
        "--review",
        type=Path,
        help="Scan a trusted local extract instead of contacting providers",
    )
    parser.add_argument(
        "--language", default="eng", help="Installed Tesseract language(s)"
    )
    args = parser.parse_args()
    dest = args.destination
    dest.mkdir()
    if args.review:
        with (dest / "review.jsonl").open("x", encoding="utf8") as stream:
            for item in leads(args.review, lambda: None, args.language):
                print(json.dumps(item, ensure_ascii=False), file=stream)
        return
    cache = Cache(args.cache, download_mb=50, retries=1, offline=args.offline)
    audit = collect(cache, lambda: None, args.reports)
    with TemporaryDirectory() as tmp:
        stage = Path(tmp)
        write_report(stage, audit)
        for name in ("matrix.csv", "gaps.csv"):
            (dest / name).write_bytes((stage / name).read_bytes())
    regions = audit.pop("regional")
    countries = audit.pop("countries")
    audit["regional_rows"] = len(regions)
    audit["regional_countries"] = sorted({r["iso"] for r in regions})
    audit["mapped_reports"] = sum("osm_features" in r for r in countries)
    audit["hospital_gaps"] = sorted(r["iso"] for r in countries if "hospitals" not in r)
    with (dest / "matrix.csv").open(encoding="utf-8-sig") as stream:
        rows = list(csv.DictReader(stream))
    assert all(r["source_url"] and r["sha256"] for r in rows if r["value"])
    assert len({(r["iso3"], r["area"], r["indicator"]) for r in rows}) == len(rows)
    (dest / "sources.json").write_text(
        json.dumps(audit, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf8",
    )
    print(
        audit["coverage"],
        "regional",
        len(audit["regional_countries"]),
        len(regions),
        "mapped",
        audit["mapped_reports"],
        "failures",
        audit["failures"],
    )


if __name__ == "__main__":
    main()
