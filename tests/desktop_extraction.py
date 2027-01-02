"""Optional extra Desktop lifecycle workload using only generated images."""

import json
import os
import runpy
from pathlib import Path
from tempfile import TemporaryDirectory

from qgis.core import QgsProcessingContext, QgsProcessingFeedback
from qgis.PyQt.QtGui import QImage


def exercise(root, registry, log):
    from survey_tools.document_provider import LocalModels

    with TemporaryDirectory() as temp:
        path = Path(temp) / "scan.pdf"
        runpy.run_path(str(root / "qa/phase4c4/hospital_r71.py"))["fixture"](path)
        out = Path(temp) / "result"
        algorithm = registry.createAlgorithmById("surveytools:hospital_extract")
        params = {
            "INPUT": str(path),
            "SOURCE": "Synthetic QA",
            "ISO3": "EGY",
            "OCR": 3,
            "COLUMN": "1/1",
            "OUTPUT": str(out),
            "LANG": "eng",
        }
        _, ok = algorithm.run(params, QgsProcessingContext(), QgsProcessingFeedback())
        assert ok
        rows = [
            json.loads(line)
            for line in (out / "review.jsonl").read_text(encoding="utf8").splitlines()
        ]
        assert len(rows) == 4 and all(r["review"] == "required" for r in rows)
        assert {r["area"]: r["value"] for r in rows} == {
            "Alexandria": 137,
            "Cairo": 371,
            "North": 24,
            "South": 52,
        }
        print("Registered OCR four review rows", file=log, flush=True)
        if os.environ["QA_EXTRACTION"] == "worker":
            import subprocess

            subprocess.run(
                [
                    "pdftoppm",
                    "-singlefile",
                    "-scale-to",
                    "1200",
                    str(path),
                    str(Path(temp) / "scan"),
                ],
                check=True,
                timeout=30,
            )
            with LocalModels(lambda: None) as worker:
                image = QImage(str(path.with_suffix(".ppm"))).convertToFormat(
                    QImage.Format_Grayscale8
                )
                assert image.save(str(worker.directory / "page.pgm"))
                data = worker.infer(0)
                proc = worker.proc
                assert any(p["words"] for p in data["panels"])
                print("Local inference", worker.info, proc.pid, file=log, flush=True)
            assert proc.poll() is not None and not worker.directory.exists()
            print("Worker reaped", proc.returncode, file=log, flush=True)
