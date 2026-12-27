"""Measure repeat redrawing separately from loading, downloads and rasterization."""

from world import sys, Cache, regions, progress, check, QgsApplication
from survey_tools.globe_map import Preview
import json
from time import perf_counter, process_time
from statistics import median
import hashlib


def run():
    start = perf_counter()
    cache = Cache(sys.argv[1], offline=True, max_mb=1600)
    rows = regions(cache, check, progress, sys.argv[2], 1, "gb")
    load = perf_counter() - start
    digest = hashlib.sha256()
    for r in rows:
        digest.update(r["wkb"])
    widget = Preview(lambda en, ar: en, lambda *a: None, lambda: None)
    widget.canvas.freeze(True)
    wall = []
    cpu = []
    for i in range(3):
        t = perf_counter()
        c = process_time()
        widget.display(rows, [rows[i]])
        cpu.append(round(process_time() - c, 4))
        wall.append(round(perf_counter() - t, 4))
        assert sum(layer.featureCount() for layer in widget.layers) == len(rows)
    widget.release()
    print(
        json.dumps(
            dict(
                iso=sys.argv[2],
                wkb_sha256=digest.hexdigest(),
                regions=len(rows),
                load=round(load, 4),
                seconds=wall,
                cpu_seconds=cpu,
                median=median(wall),
            )
        )
    )


if __name__ == "__main__":
    app = QgsApplication([], True)
    app.initQgis()
    run()
    app.exitQgis()
