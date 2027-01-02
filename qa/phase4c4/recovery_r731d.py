"""Disposable Linux fault probes. Pass the stripped 44-cell development input folder."""

import json
import multiprocessing as mp
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

from survey_tools.document_provider import LocalModels, ProviderError
from survey_tools.hospital_extract import extract_file
from survey_tools.hospital_state import store, usage
from survey_tools.hospital_watch import review


def probe(path, folder, ready=None, iso="SAU"):
    events = []

    def emit(e):
        events.append(e["event"])
        if ready and e["event"] == "stored":
            ready.set()
            mp.Event().wait(150)

    start = time.monotonic()
    rows = list(
        extract_file(
            path,
            iso3=iso,
            ocr="adaptive",
            cache_dir=folder,
            source="local",
            diagnostic=emit,
            adaptive_options={"timeout": 60},
        )
    )
    assert all(x["review"] == "required" for x in rows)
    return {
        "seconds": time.monotonic() - start,
        "values": [r["value"] for r in rows],
        "events": events,
        "cache": usage(folder),
    }


def main(src, subscription):
    results = {}
    exe = os.environ.pop("SURVEY_DOCUMENT_PYTHON")
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "pair.pdf"
        subprocess.run(["pdfunite", src / "0.pdf", src / "0.pdf", path], check=True)
        ready = mp.Event()
        p = mp.Process(target=probe, args=(path, folder, ready))
        p.start()
        try:
            assert ready.wait(130)
        finally:
            p.terminate()
            p.join()
        results["exit"] = p.exitcode
        results["resume"] = probe(path, folder)
        with store(folder) as db, db:
            db.execute("UPDATE pages SET data=X'00' WHERE k=(SELECT min(k) FROM pages)")
        results["corrupt"] = probe(path, folder)
        results["warm"] = probe(path, folder)
        with patch(
            "survey_tools.hospital_adaptive.checkpoint",
            side_effect=OSError(28, "simulated ENOSPC"),
        ):
            results["low_disk"] = probe(path, folder)
        assert all(
            results[k]["values"] == [516, 516]
            for k in ("resume", "corrupt", "warm", "low_disk")
        )
        os.environ["SURVEY_DOCUMENT_PYTHON"] = exe
        with patch.object(
            LocalModels, "infer", side_effect=ProviderError("simulated timeout")
        ):
            results["timeout"] = probe(src / "1.pdf", folder, iso="JOR")
        results["recovered"] = probe(src / "1.pdf", folder, iso="JOR")
        os.environ.pop("SURVEY_DOCUMENT_PYTHON")
        results["absent"] = probe(src / "1.pdf", folder, iso="JOR")
        entry = json.loads(subscription.read_text())[0]
        for label, offline, due in [
            ("cold", False, False),
            ("schedule", False, True),
            ("validation", False, False),
            ("offline", True, False),
        ]:
            results[label] = review(folder, entry, offline=offline, due=due)
        with patch(
            "survey_tools.hospital_watch.Cache.fetch",
            side_effect=ConnectionError("simulated disconnection"),
        ):
            results["interruption"] = review(folder, entry, offline=False)
    return results


if __name__ == "__main__":
    print(json.dumps(main(*map(Path, sys.argv[1:])), indent=2))
