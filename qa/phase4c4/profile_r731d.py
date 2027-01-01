"""Fresh process, shared checkpoint directory. Count actual worker calls, including zero-yield calls."""

import hashlib
import json
import resource
import sys
import time
from pathlib import Path
from unittest.mock import patch

from run_r731d import cpu

from survey_tools.document_provider import LocalModels
from survey_tools.hospital_extract import extract_file
from survey_tools.hospital_state import usage


def run(folder, name, cache):
    iso, url, sha = json.loads((folder / "blind.json").read_bytes())[name]
    path = folder / (name + ".pdf")
    assert hashlib.sha256(path.read_bytes()).hexdigest() == sha
    calls = []
    events = []
    original = LocalModels.infer

    def meter(self, turns):
        t = time.monotonic()
        try:
            return original(self, turns)
        finally:
            calls.append(round(time.monotonic() - t, 3))

    start = time.monotonic()
    initial = cpu()
    with patch.object(LocalModels, "infer", meter):
        rows = list(
            extract_file(
                path,
                iso3=iso,
                source=url,
                ocr="adaptive",
                cache_dir=cache,
                diagnostic=events.append,
            )
        )
    assert all(r["review"] == "required" for r in rows)
    return {
        "name": name,
        "wall": time.monotonic() - start,
        "cpu": cpu() - initial,
        "rss": resource.getrusage(0).ru_maxrss,
        "child": resource.getrusage(-1).ru_maxrss,
        "calls": calls,
        "hits": sum(e["event"] == "hit" for e in events),
        "cache": usage(cache),
        "readings": [
            [x[k] for k in ("page", "header", "area", "value", "year", "method")]
            for x in rows
        ],
    }


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3]))))
