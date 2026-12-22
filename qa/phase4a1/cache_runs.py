"""Run from repo root with system PyQGIS. Writes only into a fresh project folder."""

import argparse
import json
from pathlib import Path
import sys
from time import monotonic

sys.path[:0] = [".", "/usr/share/qgis/python/plugins"]
from qgis.core import (
    QgsApplication,
    QgsProcessingContext,
    QgsProcessingFeedback,
)
from survey_tools.geo_engine import run, Cache
from survey_tools.automation import Host


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("cache")
    parser.add_argument("output", type=Path)
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    root = args.output
    root.mkdir()
    store = Cache(args.cache, max_mb=1900, offline=args.offline)
    host = Host(QgsProcessingContext(), QgsProcessingFeedback())

    def check():
        return None

    def step(name, action="boundary", params=None, **options):
        start = monotonic()
        folder = root / name
        result = run(
            host, action, folder, options, check, store=store, **(params or {})
        )[0]
        info = json.loads((folder / "metadata.json").read_bytes())
        print(
            name,
            round(monotonic() - start, 3),
            info.get("statistics") or info.get("quality"),
            [
                (r["cache"], r["sha256"], r["retrieved"])
                for r in info.get(
                    "receipts", [info["receipt"]] if "receipt" in info else []
                )
            ],
            flush=True,
        )
        return result.get("layer"), info

    import resource

    for n in range(4):
        lyr, info = step(
            f"sites{n}",
            "osm",
            profile="low",
            sites=True,
            region="egypt",
            bbox=[29.384627233, 30.262860134999983, 30.151696029, 31.331652797],
            categories="schools colleges universities pharmacies hospitals clinics".split(),
        )
        print(
            info["processed_cache"],
            lyr.featureCount(),
            resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            info["sha256"],
        )
        del lyr


if __name__ == "__main__":
    app = QgsApplication([], False)
    app.initQgis()
    from processing.core.Processing import Processing

    Processing.initialize()
    main()
    app.exitQgis()
