"""Standalone hospital refresh and immutable reports. No network without --online."""

import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))
from scripts.hospital_discovery import scan
from survey_tools.hospital_dashboard import export, snapshot
from survey_tools.hospital_engine import (
    PERIOD,
    baseline,
    current,
    enqueue,
    refresh,
    session,
    stamp,
)

MATRIX = BASE / "docs/phase4/hospitalC/matrix"


def rediscover(root, iso):
    # Only pinned public directory URLs. No crawl of third-party links, code or documents.
    # Use current accepted data (Hospital D verified editions) instead of Hospital C baseline.
    seed, _, _ = baseline(MATRIX)
    with session(root) as db:
        accepted = current(db, seed)
        db.execute(
            "CREATE TABLE IF NOT EXISTS research(iso TEXT PRIMARY KEY,checked REAL)"
        )
        now = time.time()
        recent = {
            x[0]
            for x in db.execute(
                "SELECT iso FROM research WHERE checked>?", (now - 7 * 86400,)
            )
        }
        for code, record in accepted.items():
            # Skip if recently checked or if country has a hospital count (unless specific country requested)
            if code in recent or (code != iso if iso else record["hospitals"] != ""):
                continue
            with db:
                db.execute(
                    "INSERT OR REPLACE INTO research VALUES (?,?)", (code, time.time())
                )
            try:
                probes = scan(record)
            except (OSError, ValueError, RecursionError) as exc:
                probes = [{"error": type(exc).__name__}]
            with db:
                enqueue(
                    db,
                    stamp(),
                    {
                        "iso3": code,
                        "issues": ["unverified publication leads"],
                        "probes": probes,
                    },
                )
            time.sleep(1)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("state", type=Path)
    ap.add_argument("--country", default="", type=str.upper)
    ap.add_argument("--online", action="store_true")
    ap.add_argument("--due", action="store_true")
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--interval", default="weekly", choices=PERIOD)
    ap.add_argument(
        "--policy",
        type=Path,
        help="JSON object mapping exact publisher keys to intervals",
    )
    ap.add_argument(
        "--discover",
        action="store_true",
        help="Inspect the selected office, or the gap list. Review only.",
    )
    ap.add_argument("--output", type=Path)
    ap.add_argument(
        "--spatial",
        action="store_true",
        help="Add GPKG, QML, PDF and PNG with QGIS Python",
    )
    ap.add_argument("--publications",type=Path,help="Review only the configured statistical publications, independent of the official ledger")
    args = ap.parse_args()
    if args.publications:
        from survey_tools.hospital_watch import review
        for item in json.loads(args.publications.read_text(encoding="utf8")):
            if not args.country or args.country==item["iso"]:
                print(json.dumps(review(args.state,item,offline=not args.online,due=args.due)))
        return
    if args.discover and not args.online:
        ap.error("--discover requires --online")
    if args.output and args.output.exists():
        ap.error("Output already exists")
    policy = json.loads(args.policy.read_text(encoding="utf8")) if args.policy else {}
    if not isinstance(policy, dict):
        ap.error("Use a JSON object")
    root = args.state.resolve()
    result = refresh(
        root,
        MATRIX,
        country=args.country,
        offline=not args.online,
        due=args.due,
        resume=args.resume,
        period=args.interval,
        intervals=policy,
        progress=lambda k, i, n: print(f"{i + 1}/{n} {k}", flush=True),
    )
    if args.discover:
        rediscover(root, args.country)
    data = snapshot(root, MATRIX)
    output = args.output or root / "reports" / datetime.now(timezone.utc).strftime(
        "%Y%m%dT%H%M%S%fZ"
    )
    app = None
    if args.spatial:
        from qgis.core import QgsApplication

        if sys.platform.startswith("linux"):
            os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
            QgsApplication.setPrefixPath(
                os.environ.get("QGIS_PREFIX_PATH", "/usr"), True
            )
        app = QgsApplication([], True)
        app.initQgis()
    try:
        export(data, output, spatial=args.spatial)
    finally:
        if app:
            app.exitQgis()
    print(
        json.dumps(
            {
                "report": str(output),
                "summary": data["summary"],
                "failures": [
                    k
                    for k, x in result.items()
                    if x["state"] in ("failed", "no matching rows")
                ],
                "queue": len(data["review"]),
            }
        )
    )


if __name__ == "__main__":
    main()
