import json
import gc
import sys
import tempfile

sys.path[:0] = [".", "/usr/share/qgis/python/plugins"]
from qgis.core import QgsApplication

app = QgsApplication([], False)
app.setPrefixPath("/usr", True)
app.initQgis()
from processing.core.Processing import Processing

Processing.initialize()
from survey_tools.service_workflow import SurveyProvider
from pathlib import Path
import processing

provider = SurveyProvider()
app.processingRegistry().addProvider(provider)
import resource
import time
import csv
import shutil

n = int(sys.argv[1])
copies = int(sys.argv[2])


# Optional repetitions share a process to expose retention between datasets.
def benchmark():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        workflow = Path("examples/batch_xy.json").resolve()
        original = root / "sample.csv"
        with original.open("w") as f:
            f.write("id,x,y\n")
            for i in range(n):
                f.write(f"{i + 1},{30 + i % 1000 * 0.001},{20 + i // 1000 * 0.001}\n")
        files = [original]
        for i in range(1, copies):
            files.append(Path(shutil.copy(original, root / f"copy{i}.csv")))
        start = time.perf_counter()
        out = processing.run(
            "surveytools:workflow",
            dict(WORKFLOW=str(workflow), FILES=list(map(str, files)), OUTPUT=tmp),
        )
        elapsed = time.perf_counter() - start
        result = json.loads(Path(out["REPORT"]).read_text(encoding="utf8"))
        assert result["summary"]["success"] == copies
        for p in files:
            index = -1
            with (root / (p.stem + "_checked.csv")).open() as f:
                for index, row in enumerate(csv.DictReader(f)):
                    if row != dict(
                        id=str(index + 1),
                        x=str(30 + index % 1000 * 0.001),
                        y=str(20 + index // 1000 * 0.001),
                    ):
                        raise ValueError(index)
                assert index + 1 == n
        gc.collect()
        print(
            "bytes",
            sum((root / (p.stem + "_checked.csv")).stat().st_size for p in files),
        )
        usage = resource.getrusage(resource.RUSAGE_SELF)
        print(
            n,
            copies,
            round(elapsed, 3),
            usage.ru_maxrss,
            round(usage.ru_utime + usage.ru_stime, 3),
        )


for run in range(int(sys.argv[3]) if len(sys.argv) > 3 else 1):
    benchmark()
    if len(sys.argv) > 3 and Path("/proc/self/status").exists():
        gc.collect()
        print(
            "post-run KiB",
            Path("/proc/self/status").read_text().split("VmRSS:")[1].split()[0],
        )
