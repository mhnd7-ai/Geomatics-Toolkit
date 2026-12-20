"""Crash only a disposable worker after a durable export, then reopen in a fresh interpreter."""

import os
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
from time import perf_counter
from hashlib import sha256
from multiprocessing import get_context


def worker(root, mode):
    sys.path[:0] = [".", "/usr/share/qgis/python/plugins"]
    from qgis.core import QgsApplication, QgsProcessingContext, QgsProcessingFeedback
    from processing.core.Processing import Processing
    from survey_tools.batch import run_batch
    from survey_tools.automation import Host, crs_check

    app = QgsApplication([], False)
    app.setPrefixPath("/usr", True)
    app.initQgis()
    Processing.initialize()

    def interrupt(index, total, filename, step):
        if mode == "new" and step.startswith("table "):
            os._exit(73)

    try:
        report = run_batch(
            root / "B.json",
            root / "out",
            progress=interrupt,
            recovery=mode,
            registry=Host(QgsProcessingContext(), QgsProcessingFeedback()).registry(),
            crs_check=crs_check,
        )
        assert report["summary"]["success"] == 1
    finally:
        app.exitQgis()


def snapshot(root):
    return {
        p: (sha256(p.read_bytes()).digest(), p.stat().st_mtime_ns)
        for p in root.rglob("*")
        if p.suffix in {".gpkg", ".xlsx", ".csv", ".pdf", ".png"}
    }


if __name__ == "__main__":
    sys.path.insert(0, ".")
    import json
    from survey_tools.presets import preset

    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        out = root / "out"
        out.mkdir()
        shutil.copy("examples/neighborhood_services.gpkg", root)
        (root / "B.json").write_text(
            json.dumps(preset("B", organized=True, spreadsheet=True))
        )
        for mode, code in [("new", 73), ("resume", 0)]:
            t = perf_counter()
            process = get_context("spawn").Process(target=worker, args=(root, mode))
            process.start()
            process.join()
            print(mode, process.exitcode, round(perf_counter() - t, 3))
            assert process.exitcode == code
            if mode == "new":
                previous = snapshot(root)
                assert (out / "06_Atlas/06_atlas/atlas.pdf") in previous
                assert not (out / "04_Analysis/04_result.csv").exists()
            else:
                current = snapshot(root)
                assert previous.items() <= current.items()
                assert (out / "04_Analysis/04_result.csv") in current
                assert (out / "10_Final_Summary/10_summary-2.pdf") in current
                print("Verified unchanged hashes and timestamps", len(previous))
