"""Replay the exact captured cache with a concurrent lock holder, then time scoped imports."""

import argparse
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from survey_tools.coverage_refresh import update
from survey_tools.recovery import acquire


def benchmark(cache):
    base = Path(__file__).resolve().parents[2] / "docs/phase4/coverage826b"
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        target = root / "audit"
        with acquire(cache):
            start = time.perf_counter()
            subprocess.run(
                [
                    sys.executable,
                    str(Path(__file__).with_name("audit826b.py")),
                    str(cache),
                    str(target),
                    "--offline",
                ],
                check=True,
                timeout=240,
            )
            for name in ("matrix.csv", "years.csv", "series.csv", "gaps.csv"):
                if (target / name).read_bytes() != (base / name).read_bytes():
                    raise ValueError(f"Snapshot mismatch in {name}")
            print(
                "Concurrent offline read (four files equal)",
                time.perf_counter() - start,
            )
        for iso, metric in [("", ""), ("", "hospitals"), ("JOR", "hospitals")]:
            start = time.perf_counter()
            result = update(root, cache, lambda: None, iso, metric, offline=True)
            rss = None
            if sys.platform.startswith("linux"):
                import resource

                rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            print(
                iso,
                metric,
                result,
                round(time.perf_counter() - start, 3),
                rss,
                flush=True,
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    benchmark(parser.parse_args().cache)
