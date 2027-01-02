"""One packaged, registered Processing call. Manifest has no reference data."""

import hashlib
import json
import resource
import sys
import time
from pathlib import Path

from measure_r72 import processing


def cpu():
    return sum(
        x.ru_utime + x.ru_stime for x in [resource.getrusage(0), resource.getrusage(-1)]
    )


if __name__ == "__main__":
    base, name, folder = sys.argv[1:4]
    method = sys.argv[4] if len(sys.argv) > 4 else "adaptive"
    p = Path(base) / (name + ".pdf")
    iso, url, sha = json.loads((Path(base) / "blind.json").read_text())[name]
    assert hashlib.sha256(p.read_bytes()).hexdigest() == sha
    t = time.monotonic()
    start = cpu()
    rows = []
    from survey_tools.document_provider import LocalModels

    calls = []
    events = []
    original = LocalModels.infer

    def measured(self, turns):
        start = time.monotonic()
        try:
            return original(self, turns)
        finally:
            calls.append(round(time.monotonic() - start, 3))

    LocalModels.infer = measured
    version = None
    failure = None
    try:
        version, rows = processing(p, iso, url, [], "auto", method, events)
    except AssertionError as exc:
        failure = str(exc)[-500:]
    out = {
        "name": name,
        "sha": sha,
        "iso": iso,
        "qgis": version,
        "error": failure,
        "elapsed": round(time.monotonic() - t, 3),
        "cpu": round(cpu() - start, 3),
        "rss": resource.getrusage(0).ru_maxrss,
        "child": resource.getrusage(-1).ru_maxrss,
        "rows": rows,
        "events": events,
        "calls": calls,
    }
    Path(folder, name + ".json").write_text(
        json.dumps(out, ensure_ascii=False), encoding="utf8"
    )
    print(name, version, len(rows), out["elapsed"], failure, flush=True)
