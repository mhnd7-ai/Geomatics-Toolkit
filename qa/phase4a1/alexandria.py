"""Run from repo root with system PyQGIS. Writes only into a fresh project folder."""

import argparse
from collections import Counter
import json
from pathlib import Path
import sys
from time import monotonic

sys.path[:0] = [".", "/usr/share/qgis/python/plugins"]
from qgis.core import (
    QgsApplication,
    QgsProcessingContext,
    QgsProcessingFeedback,
    QgsField,
)
from qgis.PyQt.QtCore import QMetaType
from survey_tools.geo_engine import run, Cache
from survey_tools.automation import Host
from survey_tools.atlas import atlas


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

    _, catalog = step("catalog", "discover", iso="EGY")
    print(catalog["countries"])
    gb, _ = step("gb", iso="EGY", level=1, query="Alexandria")
    assert gb.featureCount() == 1
    print(next(gb.getFeatures())["shapeID"])
    gb2, _ = step("gb2", iso="EGY", level=2)
    hdx, _ = step("hdx", provider="hdx", level=1, query="Alexandria")
    assert hdx.featureCount() == 1
    code = next(hdx.getFeatures())["adm1_pcode"]
    regions, info = step("districts", provider="hdx", level=2, parent=code)
    assert regions.featureCount() > 0
    print("Reference codes", sorted(f["adm2_pcode"] for f in regions.getFeatures()))
    points, meta = step(
        "services",
        "osm",
        region="egypt",
        sites=True,
        profile="low",
        bbox=info["quality"]["extent"],
        categories="schools colleges universities pharmacies hospitals clinics".split(),
    )
    for stem, entry in meta["outputs"].items():
        print(stem, entry["quality"])
    print("PBF cache", meta["processed_cache"])
    _, review = step(
        "match",
        "match",
        dict(layer=points, areas=points),
        mapping=[dict(name="name", id="osm_ref", category="category")] * 2,
        namespaces=["osm"] * 2,
        radius_m=75,
    )
    print("Object pairs", review["review"])
    _, parents = step(
        "parents",
        "hierarchy",
        dict(layer=regions, areas=hdx),
        mapping=[dict(id="adm2_pcode", parent="adm1_pcode"), dict(id="adm1_pcode")],
    )
    print("Parents", parents["review"])
    _, comparison = step(
        "crosswalk",
        "hierarchy",
        dict(layer=regions, areas=gb2),
        mapping=[dict(id="adm2_pcode"), dict(id="shapeID")],
    )
    print("Crosswalk", comparison["review"])
    merged, _ = step(
        "combined",
        "combine",
        dict(layer=hdx, areas=gb),
        mapping=[
            dict(id="adm1_pcode", name="adm1_name"),
            dict(id="shapeID", name="shapeName"),
        ],
        namespaces=["hdx", "gb"],
    )
    assert merged.featureCount() == 2
    skipped = meta["excluded_invalid"]
    print("Excluded for invalid geometry", len(skipped))

    def overlay(name, op, source, **kwargs):
        return step(
            name, "spatial", dict(layer=source, areas=regions), operation=op, **kwargs
        )[0]

    clipped = overlay("sites", "clip", points)
    joined = overlay("join", "join", clipped, predicate="contains")
    counts = overlay("counts", "count", clipped, target_epsg=32635)
    sites = overlay("atlas_sites", "extract", clipped, target_epsg=32635)
    totals = Counter(
        (f["region_adm2_pcode"], f["category"])
        for f in joined.getFeatures()
        if f["match_count"] == 1
    )
    assert all(
        sum(n for (key, c), n in totals.items() if key == f["adm2_pcode"])
        == f["service_count"]
        for f in counts.getFeatures()
    )
    print(
        "Assigned",
        sum(totals.values()),
        sorted(Counter(f["category"] for f in clipped.getFeatures()).items()),
    )
    (root / "audit.json").write_text(
        json.dumps(
            dict(
                excluded=skipped,
                counts=[[*k, v] for k, v in totals.items()],
                license=meta["license"],
                credit=meta["attribution"],
            ),
            indent=2,
        )
    )
    copy = counts
    assert (
        copy.addExpressionField("NULL", QgsField("population", QMetaType.Type.Double))
        >= 0
    )
    print(
        atlas(
            copy, sites, "adm2_name", "population", root / "atlas", dict(dpi=96), check
        )[1]
    )


if __name__ == "__main__":
    app = QgsApplication([], False)
    app.initQgis()
    from processing.core.Processing import Processing

    Processing.initialize()
    main()
    app.exitQgis()
