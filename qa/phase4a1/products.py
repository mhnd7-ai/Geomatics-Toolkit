import sys, tempfile, json

sys.path[:0] = [".", "/usr/share/qgis/python/plugins"]
from qgis.core import QgsApplication, QgsProcessingContext, QgsProcessingFeedback

app = QgsApplication([], False)
app.initQgis()
from processing.core.Processing import Processing

Processing.initialize()
from survey_tools.automation import Host
from survey_tools.geo_engine import run, Cache
from pathlib import Path

host = Host(QgsProcessingContext(), QgsProcessingFeedback())
store = Cache(sys.argv[1], offline="--offline" in sys.argv, max_mb=1900)
from survey_tools.geo_grid import remote

for key in ["dem", "cover", "worldpop", "hydro"]:
    try:
        with tempfile.TemporaryDirectory() as tmp:
            meta = {}
            if key == "hydro":
                p = Path(tmp) / key
                l = run(
                    host,
                    "hydro",
                    p,
                    dict(
                        accepted_license=True,
                        region="gr",
                        member="hybas_gr_lev03_v1c.shp",
                        required=["HYBAS_ID", "NEXT_DOWN"],
                    ),
                    lambda: None,
                    store=store,
                )[0]["layer"]
                print(
                    key,
                    l.featureCount(),
                    l.fields().names(),
                    json.loads((p / "metadata.json").read_bytes())["quality"],
                )
                del l
            else:
                bbox = (
                    [29.98, 30.2, 30.02, 30.24]
                    if key != "worldpop"
                    else [178.4, -18.2, 178.6, -18.1]
                )
                remote(
                    store,
                    key,
                    Path(tmp),
                    dict(iso="FJI", bbox=bbox),
                    meta,
                    lambda: None,
                    lambda *args: None,
                )
                q = meta["quality"]
                print(key, len(meta["tiles"]), q["width"], q["height"], q["bands"])
    except Exception:
        raise
del host
app.exitQgis()
