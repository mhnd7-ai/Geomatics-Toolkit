"""Explicit alternate resolution for candidates only, never update analytical rows."""

from world import sys, Cache, Path, QgsApplication, check, progress, record, QgsGeometry
from survey_tools.geo_catalog import catalog
from survey_tools.geo_import import vector
import time


def run(c, folder):
    for r in catalog(c, check, progress)[0]:
        iso = r["boundaryISO"]
        if r["boundaryType"] != "ADM2" or iso not in sys.argv[3:]:
            continue
        time.sleep(1)
        try:
            layer = vector(folder / (iso + "0") / "coverage/data.gpkg", {}, check)
            from qgis.core import QgsCoordinateTransform, QgsCoordinateTransformContext
            from survey_tools.geo_import import crs

            g = QgsGeometry(next(layer.getFeatures()).geometry())
            t = QgsCoordinateTransform(
                layer.crs(), crs(4326), QgsCoordinateTransformContext()
            )
            t.setAllowFallbackTransforms(False)
            assert not g.transform(t)
            parent = record(g, "local", iso, 1, "review", "sample", "parent")
            with c.fetch(
                r["simplifiedGeometryGeoJSON"],
                "geojson",
                check,
                version=r["boundaryID"],
            ) as (path, receipt):
                from survey_tools.globe_data import rows

                child = vector(path, {}, check)
                candidates = rows(
                    child,
                    "gb",
                    iso,
                    2,
                    r["boundaryID"],
                    r["simplifiedGeometryGeoJSON"],
                    check,
                    parent,
                )
                print(
                    iso,
                    r["boundaryID"],
                    receipt["sha256"],
                    len(candidates),
                    "simplified candidates",
                    sum(row["invalid"] for row in candidates),
                    "invalid",
                    flush=True,
                )
                del child
        except Exception as e:
            print(iso, type(e).__name__, str(e)[:120], flush=True)


if __name__ == "__main__":
    app = QgsApplication([], False)
    app.initQgis()
    run(Cache(sys.argv[1], download_mb=100, retries=0, max_mb=3000), Path(sys.argv[2]))
    app.exitQgis()
