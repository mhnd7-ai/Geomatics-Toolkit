"""Measure a synthetic interruption, atlas and PDF on the worker provider."""

import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

sys.path[:0] = [".", "/usr/share/qgis/python/plugins"]
from qgis.core import QgsApplication, QgsProcessingContext, QgsProcessingFeedback
from processing.core.Processing import Processing
from survey_tools.batch import run_batch
from survey_tools.automation import Host, crs_check
from survey_tools.workflow import save_workflow
from survey_tools.presets import preset

app = QgsApplication([], False)
app.setPrefixPath("/usr", True)
app.initQgis()
Processing.initialize()


def test():
    import shutil

    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        source = Path(shutil.copy("examples/neighborhood_services.gpkg", root))
        path = root / "B.json"
        options = dict(
            registry=Host(QgsProcessingContext(), QgsProcessingFeedback()).registry(),
            crs_check=crs_check,
        )
        save_workflow(preset("B"), path, **options)

        def interrupt(i, *args):
            if i == 6:
                raise KeyboardInterrupt

        try:
            run_batch(path, root, recovery="new", progress=interrupt, **options)
        except KeyboardInterrupt:
            pass
        start = perf_counter()
        result = run_batch(path, root, recovery="resume", **options)
        elapsed = perf_counter() - start
        assert result["summary"]["success"] == 1
        times = {s["id"]: s["duration_s"] for s in result["files"][0]["steps"]}
        assert (
            source.read_bytes()
            == Path("examples/neighborhood_services.gpkg").read_bytes()
        )
        print(
            "resume,atlas,population report (s)",
            *[round(v, 5) for v in [elapsed, times["atlas"], times["population"]]],
        )


for i in range(3):
    test()
app.exitQgis()
