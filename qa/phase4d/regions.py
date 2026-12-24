"""Live Geofabrik extracts at administrative scale, with explicit source selection."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
from qgis.core import QgsApplication, QgsProcessingContext, QgsProcessingFeedback
from survey_tools.geo_store import Cache
from survey_tools.geo_catalog import INDEX
from survey_tools.geo_engine import run


def verify(root):
    from survey_tools.automation import Host

    host = Host(QgsProcessingContext(), QgsProcessingFeedback())
    cache = Cache(root / "cache", connect=45, read=90)
    # The catalog's region ID can differ from its downloadable filename.
    print("Fetching Geofabrik index", flush=True)
    with cache.fetch(INDEX, "json", lambda: None) as (path, _):
        catalog = [item["properties"] for item in json.loads(path.read_bytes())["features"]]
    for slug, box in [
        ("bremen", [8.4, 52.9, 9.1, 53.7]),
        ("hamburg", [8.3, 53.3, 10.4, 54.1]),
        ("district-of-columbia", [-77.15, 38.78, -76.88, 39.01]),
    ]:
        candidates = [row["id"] for row in catalog
                      if row.get("urls", {}).get("pbf", "").endswith("/" + slug + "-latest.osm.pbf")]
        assert len(candidates) == 1, (slug, candidates)
        region = candidates[0]
        options = dict(provider="overpass", fallback="osm", region=region,
                       bbox=box, categories=["schools", "hospitals", "pharmacies"], sites=True)
        ids = []
        for offline in (False, True):
            cache.offline = offline
            dest = root / (slug + str(offline))
            result = run(host, "osm", dest, options, lambda: None, store=cache)
            meta = json.loads((dest / "metadata.json").read_bytes())
            receipt = meta["receipts"][0]
            assert meta["coverage"] == region and meta["fallback"]["selected"] == "osm"
            assert receipt["host"] == "download.geofabrik.de"
            assert receipt["cache"] == ("hit" if offline else "download")
            layer = result[0]["layer"]
            assert layer.isValid() and layer.featureCount() > 0
            ids.append(sorted(str(f["osm_ref"]) for f in layer.getFeatures()))
            print("REGION", region, receipt["cache"], len(ids[-1]), receipt["sha256"], flush=True)
            del layer, result
        assert ids[0] == ids[1]


if __name__ == "__main__":
    QgsApplication.setPrefixPath("/usr", True)
    app = QgsApplication([], False)
    app.initQgis()
    try:
        with TemporaryDirectory() as tmp:
            verify(Path(tmp))
    finally:
        app.exitQgis()
