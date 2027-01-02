"""Registered Processing smoke on a real stripped reference PDF, or worker timing."""

import hashlib
import json
import resource
import sys
import time
from pathlib import Path

if __name__ == "__main__":
    path, manifest = map(Path, sys.argv[1:3])
    d = next(d for d in json.loads(manifest.read_text()) if d["file"] == path.name)
    assert hashlib.sha256(path.read_bytes()).hexdigest() == d["sha256"]
    if "warm" in sys.argv:
        from survey_tools.document_provider import LocalModels, run

        with LocalModels(lambda: None) as client:
            run(
                [
                    "pdftoppm",
                    "-singlefile",
                    "-gray",
                    "-scale-to",
                    "3308",
                    str(path),
                    str(client.directory / "page"),
                ],
                lambda: None,
            )
            timings = []
            for _ in range(2):
                start = time.monotonic()
                result = client.infer(0)
                timings.append([time.monotonic() - start, result["seconds"]])
            print(
                json.dumps(
                    {"worker": client.info, "timings": timings, "page": path.name}
                )
            )
    else:
        from measure_r72 import processing

        mode = "local_pixels" if "local" in sys.argv else "ai_pixels"
        if "adaptive" in sys.argv:
            mode = "adaptive"
        start = time.monotonic()
        version, rows = processing(path, d["iso"], d["url"], (), "auto", mode)
        assert all(
            r["review"] == "required" and r["method"].startswith("ocr-") for r in rows
        )
        if mode == "ai_pixels" or (mode == "adaptive" and "local" not in sys.argv):
            assert any(r.get("models") for r in rows)
        values = [r["value"] for r in rows]
        assert values == d["reference"], values
        print(
            json.dumps(
                {
                    "version": version,
                    "mode": mode,
                    "page": path.name,
                    "sha256": d["sha256"],
                    "values": values,
                    "seconds": time.monotonic() - start,
                    "rss_kib": resource.getrusage(0).ru_maxrss,
                    "child_kib": resource.getrusage(-1).ru_maxrss,
                    "methods": [r["method"] for r in rows],
                }
            )
        )
