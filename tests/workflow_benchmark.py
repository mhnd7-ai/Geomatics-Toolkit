import csv
import sys
import time
import resource
import tempfile
import os
from pathlib import Path

sys.path.insert(0, os.getcwd())
from scripts.workflow import load_workflow, run_workflow

n = int(sys.argv[1])
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    job = load_workflow("examples/repeat_survey.json")
    with (root / "survey_points.csv").open("w") as f:
        f.write("point_number,easting,northing,elevation\n")
        for i in range(n):
            f.write(f"{i + 1},{500000 + i % 10000},{3100000 + i // 10000},10\n")
    os.link(root / "survey_points.csv", root / "revisit_points.csv")
    start = time.perf_counter()
    results = run_workflow(job, root)
    elapsed = time.perf_counter() - start
    assert results[1].counts == {"written": n}
    with (root / "repeat_report.csv").open() as f:
        reader = csv.reader(f)
        next(reader)
        for index, row in enumerate(reader, 1):
            if row != [str(index), "within", "0.0", "0.0", "0.0", "0.0"]:
                raise ValueError(index)
        assert index == n
    usage = resource.getrusage(resource.RUSAGE_SELF)
    print(
        n,
        round(elapsed, 3),
        usage.ru_maxrss,
        round(usage.ru_utime + usage.ru_stime, 3),
        (root / "repeat_report.csv").stat().st_size,
    )
