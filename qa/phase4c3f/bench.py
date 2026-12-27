"""Linux packaged benchmark. Run each size in a fresh process."""
import json
import resource
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from qgis.PyQt.QtCore import QEvent, QCoreApplication
from qgis.core import QgsApplication, QgsGeometry, QgsRectangle, QgsPointXY, Qgis

QgsApplication.setPrefixPath("/usr", True)
app = QgsApplication([], True)
app.initQgis()


def run(tmp, n, polygon):
    from checks import options, check, record, prepare, render
    from survey_tools.thematic import plan
    cache, opts = options(tmp)
    cache.offline = True
    rows = [record(QgsGeometry.fromRect(QgsRectangle(0, 0, 10, 10)),
                   "local", "TEST", 1, "v", "1", "Test")]
    src = tmp / "input.geojson"
    with src.open("w") as stream:
        stream.write('{"type":"FeatureCollection","features":[')
        for i in range(n):
            if i:
                stream.write(",")
            if polygon:
                point = QgsPointXY((i % 40 + .5)/4, (i // 40 + .5)/4)
                geom = QgsGeometry.fromPointXY(point).buffer(.1, 256).asJson(16)
            else:
                geom = '{"type":"Point","coordinates":[%f,%f]}' % (
                    (i % 1000 + .5)/100, (i // 1000 + .5)/100)
            stream.write('{"type":"Feature","properties":{"amount":%d,"cat":"c%d"},"geometry":%s}'
                         % (i % 1000 + 1, i % 5, geom))
        stream.write("]}")
    prepare(cache, check, check, rows, dict(opts, source="local", input=str(src)), tmp/"data")
    path = tmp / "data/features/data.gpkg"

    def measure(tag, fn):
        start = time.monotonic()
        result = fn()
        assert result["audit"]["count"] == n
        if tag.startswith("quantile"):
            assert sum(e["count"] for e in result["legend"]) == n
        print(json.dumps([Qgis.QGIS_VERSION, n, tag, round(time.monotonic()-start, 3),
                          round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024, 1),
                          result["selected"]]), flush=True)

    measure("plan", lambda: plan(path, "amount", "measurement"))
    measure("category", lambda: render(path, tmp/"categories", "cat"))
    for i in range(30 if polygon else 1):
        # This standalone process has no running Qt event loop. Complete deferred
        # destruction between exports only here, never in the user's QGIS session.
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        measure("quantile" + str(i), lambda: render(path, tmp/str(i), "amount",
                                                   classification=dict(method="quantile", classes=5)))
    measure("circles", lambda: render(path, tmp/"circles", "amount", proportional=True))


try:
    with TemporaryDirectory() as directory:
        run(Path(directory), int(sys.argv[1]), "--polygon" in sys.argv)
finally:
    app.exitQgis()
