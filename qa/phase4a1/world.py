"""Run from repo root with system PyQGIS. Writes only into a fresh project folder."""

import json
from pathlib import Path
import sys
from time import monotonic

sys.path[:0] = [".", "/usr/share/qgis/python/plugins"]
from qgis.core import (
    QgsApplication,
    QgsFeatureRequest,
    QgsProcessingContext,
    QgsProcessingFeedback,
    QgsField,
)
from qgis.PyQt.QtCore import QMetaType
from survey_tools.geo_engine import run, Cache
from survey_tools.automation import Host
from survey_tools.atlas import atlas


from survey_tools.geo_catalog import recommend
import resource
import traceback


def check():
    pass


def region(root, iso, cache):
    start = monotonic()
    host = Host(QgsProcessingContext(), QgsProcessingFeedback())

    def get(name, action, params=None, **options):
        path = root / name
        value = run(host, action, path, options, check, store=cache, **(params or {}))[
            0
        ].get("layer")
        return value, json.loads((path / "metadata.json").read_bytes())

    _, catalog = get("levels", "discover", iso=iso)
    polygons, b = get("regions", "boundary", provider="ne", iso=iso, level=1)
    points, p = get("towns", "places", iso=iso)
    # Use the smallest nondegenerate valid subdivision containing a mapped settlement.
    selected = None
    for area in sorted(polygons.getFeatures(), key=lambda f: f.geometry().area()):
        g = area.geometry()
        if not g.isGeosValid() or g.isEmpty() or g.boundingBox().width() > 15:
            continue
        if any(g.contains(f.geometry()) for f in points.getFeatures()):
            selected = area
            break
    if selected is None:
        raise ValueError("No valid sample")
    chosen = polygons.materialize(QgsFeatureRequest(selected.id()))
    e = chosen.extent()
    rec = recommend([e.xMinimum(), e.yMinimum(), e.xMaximum(), e.yMaximum()])
    target = 6933 if rec == "geodesic" else int(rec.split(":")[1])
    params = dict(layer=points, areas=chosen)
    subset, _ = get(
        "inside",
        "spatial",
        params,
        operation="extract",
        predicate="contains",
        target_epsg=target,
    )
    counts, stats = get(
        "counts", "spatial", params, operation="count", target_epsg=target
    )
    assert subset.featureCount() == next(counts.getFeatures())["service_count"] > 0
    _, match = get(
        "review",
        "match",
        dict(layer=subset, areas=subset),
        mapping=[dict(id="NE_ID", name="NAME")] * 2,
        namespaces=["NE"] * 2,
        radius_m=1000,
    )
    grid = counts
    assert (
        grid.addExpressionField("NULL", QgsField("population", QMetaType.Type.Double))
        >= 0
    )
    pages = atlas(
        grid,
        subset,
        "name",
        "population",
        root / "atlas",
        dict(dpi=96, png=False, individual=False),
        check,
    )[1]
    assert pages["pages"] == 1 and (root / "atlas/credits.pdf").is_file()
    return dict(
        iso=iso,
        levels=list(catalog["countries"].get(iso, {}).get("levels", {})),
        id=selected["adm1_code"],
        region=selected["name"],
        features=subset.featureCount(),
        available=points.featureCount(),
        admin1=polygons.featureCount(),
        invalid=b["quality"]["invalid"],
        empty=b["quality"]["empty"],
        review=match["review"],
        crs=target,
        versions=[b["version"][:12], p["version"][:12]],
        elapsed=round(monotonic() - start, 3),
        rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        atlas=1,
        offline=cache.offline,
    )


def main():
    root = Path(sys.argv[2])
    root.mkdir()
    countries = (
        sys.argv[3:] or "EGY SAU ARE ITA DEU USA BRA JPN AUS ZAF IDN FJI".split()
    )
    for iso in countries:
        try:
            first = None
            for offline in (False, True):
                path = root / (iso + str(offline))
                path.mkdir()
                row = region(path, iso, Cache(sys.argv[1], offline=offline))
                stable = {
                    k: v
                    for k, v in row.items()
                    if k not in ("elapsed", "rss_kib", "offline")
                }
                if first is not None:
                    assert stable == first
                first = stable
                print(json.dumps(row, ensure_ascii=False), flush=True)
        except Exception:
            print("FAILED", iso, flush=True)
            traceback.print_exc()
            raise


if __name__ == "__main__":
    app = QgsApplication([], False)
    app.initQgis()
    from processing.core.Processing import Processing

    Processing.initialize()
    main()
    app.exitQgis()
