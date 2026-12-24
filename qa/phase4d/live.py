"""Opt-in live QGIS checks. Urban windows are not province-wide totals."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from qgis.core import QgsApplication, QgsProcessingContext, QgsProcessingFeedback, Qgis
from survey_tools.geo_store import Cache, NetworkError
from survey_tools.geo_engine import run

WINDOWS = [
    ("EG-Cairo", 31.244, 30.048),
    ("JP-Tokyo", 139.704, 35.691),
    ("DE-Berlin", 13.405, 52.520),
    ("MX-CDMX", -99.140, 19.430),
    ("AR-Buenos-Aires-City", -58.390, -34.606),
    ("AU-NSW-Sydney", 151.208, -33.874),
]


def verify(root):
    from survey_tools.automation import Host
    host = Host(QgsProcessingContext(), QgsProcessingFeedback())
    cache = Cache(root / "cache")
    failed = []
    for name, x, y in WINDOWS + [("MC-Monaco", 7.42, 43.735)]:
        extent = .12 if name == "MC-Monaco" else .015
        opts = dict(provider="overpass", categories=["schools", "hospitals", "pharmacies"],
                    sites=True, bbox=[x-extent, y-extent, x+extent, y+extent])
        if name == "MC-Monaco":
            opts.update(fallback="osm", region="monaco")
        results = []
        for offline in (False, True):
            cache.offline = offline
            dest = root / (name + str(offline))
            try:
                layer = run(host, "osm", dest, opts, lambda: None, store=cache)[0]["layer"]
            except NetworkError as exc:
                print("LIVE_ERROR", name, exc.diagnostic, flush=True)
                failed.append(name)
                break
            meta = json.loads((dest / "metadata.json").read_bytes())
            receipt = meta["receipts"][0]
            assert receipt["cache"] == ("hit" if offline else "download")
            assert receipt["host"] == ("download.geofabrik.de" if name == "MC-Monaco" else "overpass-api.de")
            assert layer.isValid() and layer.featureCount() > 0
            results.append(sorted(str(f["osm_ref"]) for f in layer.getFeatures()))
            print("D_RESULT", name, receipt["host"], receipt["cache"], receipt.get("method", "GET"),
                  len(results[-1]), receipt.get("recovery"), receipt["sha256"], flush=True)
            del layer
        else:
            assert results[0] == results[1]
    if failed:
        raise RuntimeError(failed)


if __name__ == "__main__":
    QgsApplication.setPrefixPath("/usr", True)
    app = QgsApplication([], False)
    app.initQgis()
    from osgeo import gdal
    print(Qgis.QGIS_VERSION, gdal.VersionInfo())
    try:
        with TemporaryDirectory() as tmp:
            verify(Path(tmp))
    finally:
        app.exitQgis()
