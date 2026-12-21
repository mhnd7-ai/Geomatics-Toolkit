"""Single-process synthetic import with verified feature and duplicate counts."""

from pathlib import Path
import resource
import sys
from tempfile import TemporaryDirectory
from time import perf_counter, process_time
import json

sys.path[:0] = [".", "/usr/share/qgis/python/plugins"]
from qgis.core import QgsApplication, QgsProcessingContext, QgsProcessingFeedback, Qgis
from survey_tools.automation import Host
from survey_tools.geo_engine import run


def benchmark(n):
    with TemporaryDirectory() as d:
        src = Path(d) / "نقط.csv"
        with src.open("w") as f:
            f.write("x,y,id\n")
            for i in range(n):
                f.write(f"{29 + i / 1000000},31,{i:08}\n")
        dst = Path(d) / "result"
        start = perf_counter()
        cpu = process_time()
        out, stats = run(
            Host(QgsProcessingContext(), QgsProcessingFeedback()),
            "import",
            dst,
            dict(source_epsg=4326, profile=sys.argv[2]),
            lambda: None,
            source=src,
        )
        report = json.loads((dst / "metadata.json").read_bytes())["quality"]
        assert (
            stats["features"] == report["valid"] == n
            and not report["duplicate_geometry"]
        )
        print(
            Qgis.QGIS_VERSION,
            sys.argv[2],
            n,
            round(perf_counter() - start, 3),
            round(process_time() - cpu, 3),
            resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            (dst / "data.gpkg").stat().st_size,
        )
        del out


if __name__ == "__main__":
    app = QgsApplication([], False)
    app.initQgis()
    benchmark(int(sys.argv[1]))
    app.exitQgis()
