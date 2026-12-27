"""Linux. Run from repo root with PYTHONPATH=. and an isolated Python."""

import json
import resource
import statistics
import subprocess
import sys
import time

from survey_tools.classification import METHODS, classify


def trial(n, method):
    # Permutation of 0..n-1 for the five decimal sizes below.
    values = ((i * 7919) % n for i in range(n))
    kwargs = (
        {"breaks": [n * i // 5 - 1 for i in range(1, 5)]} if method == "manual" else {}
    )
    start = time.perf_counter()
    result = classify(values, method, 5, **kwargs)
    elapsed = time.perf_counter() - start
    assert result.valid == sum(result.counts) == n
    assert result.mean == result.median == (n - 1) / 2
    assert result.counts == tuple(
        int(b) - (int(a) if i else -1)
        for i, (a, b) in enumerate(zip(result.boundaries, result.boundaries[1:]))
    )
    return [elapsed, resource.getrusage(resource.RUSAGE_SELF).ru_maxrss, result.status]


if __name__ == "__main__":
    if len(sys.argv) == 3:
        print(json.dumps(trial(int(sys.argv[1]), sys.argv[2])))
    else:
        print("size,method,status,s1,s2,s3,median_s,peak_kib")
        for size in (1000, 10000, 100000, 500000, 1000000):
            for name in METHODS:
                runs = [
                    json.loads(
                        subprocess.check_output(
                            [sys.executable, __file__, str(size), name]
                        )
                    )
                    for _ in range(3)
                ]
                seconds, rss, status = zip(*runs)
                print(
                    size,
                    name,
                    status[0],
                    *(round(t, 6) for t in seconds),
                    round(statistics.median(seconds), 6),
                    max(rss),
                    sep=",",
                    flush=True,
                )
