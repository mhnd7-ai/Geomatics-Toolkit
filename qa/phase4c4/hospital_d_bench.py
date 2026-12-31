"""Repeat cold offline checks on Linux. Use PYTHONPATH=. and a fresh process."""

import json
import platform
import resource
import statistics
import tempfile
import time
from pathlib import Path

from scripts.hospital_refresh import MATRIX
from survey_tools.hospital_dashboard import export, snapshot
from survey_tools.hospital_engine import refresh


def bench():
    runs = []
    for _ in range(3):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            start = time.perf_counter()
            checks = refresh(root, MATRIX)
            t = time.perf_counter()
            data = snapshot(root, MATRIX)
            export(data, root / "report")
            assert len(checks) == 51 and len(data["countries"]) == 195
            runs.append([round(t - start, 4), round(time.perf_counter() - t, 4)])
    print(
        json.dumps(
            {
                "platform": platform.platform(),
                "python": platform.python_version(),
                "refresh_and_export_seconds": runs,
                "medians": list(map(statistics.median, zip(*runs))),
                "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            }
        )
    )


if __name__ == "__main__":
    bench()
