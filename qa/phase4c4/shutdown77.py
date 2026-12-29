"""Independent native Desktop exits. Run inside Xvfb, one display per shard."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os
import re
import subprocess
import tempfile
import time
import zipfile

from qgis.core import Qgis

root = Path(__file__).resolve().parents[2]
evidence = Path(os.environ["EVIDENCE"])
evidence.mkdir(parents=True, exist_ok=True)
shard = int(os.environ["SHARD"])
version = Qgis.QGIS_VERSION_INT
assert version == int(os.environ["QGIS_VERSION"]) and 0 <= shard < 4
probe = root / "qa/phase4c4/close77.py"


def trial(i, plugin):
    mode = ("normal", "stress", "concurrent")[i % 3]
    name = f"{version}-{i:03d}-{mode}-" + ("plugin" if plugin else "clean")
    path = evidence / (name + ".log")
    with tempfile.TemporaryDirectory() as tmp:
        if plugin:
            with zipfile.ZipFile(root / "dist/survey_tools-1.10.1.zip") as package:
                package.extractall(Path(tmp) / "profiles/default/python/plugins")
        env = dict(os.environ, ATLAS_PROBE=str(root / "qa/phase4b1/probe.py"),
                   HOME=tmp, XDG_CONFIG_HOME=tmp+"/config", XDG_CACHE_HOME=tmp+"/cache",
                   XDG_DATA_HOME=tmp+"/data", OPENBLAS_NUM_THREADS="1", QT_QPA_PLATFORM="xcb",
                   VERSION="1.10.1" if plugin else "none", PYTHONFAULTHANDLER="1",
                   MODE={"normal":"0", "stress":"5", "concurrent":"2"}[mode])
        start = time.monotonic()
        with path.open("xb") as out:
            try:
                code = subprocess.run(["qgis","--nologo","--noversioncheck","--profiles-path",
                                       tmp,"--code",str(probe)], env=env, stdout=out,
                                      stderr=subprocess.STDOUT, timeout=65, check=False).returncode
            except subprocess.TimeoutExpired:
                code = "timeout"
        elapsed = time.monotonic() - start
    data = path.read_text(errors="replace")
    end = re.search(r"unloaded (\d+)", data)
    valid = end is not None and "Traceback (most recent call last)" not in data
    if plugin and mode != "normal":
        valid = valid and "drawing " in data
    prompts = data.count("EXIT77_PROMPT")
    if prompts:
        print("PROMPT77", name, [s[:250] for s in data.splitlines() if "EXIT77_PROMPT" in s], flush=True)
        valid = valid and data.count("EXIT77_RETRY idle") == prompts
    print("EXIT77", name, code, "tasks", end[1] if end else "?", "seconds", round(elapsed,3),
          "complete", int(valid), "prompts", prompts, flush=True)
    return code == 0 and valid


if __name__ == "__main__":
    outcomes = []
    with ThreadPoolExecutor(max_workers=2) as pool:
        for i in range(shard*25, shard*25 + int(os.environ.get("PAIRS", "25"))):
            order = [bool(i%2), not bool(i%2)]
            if i%3 == 2:
                jobs = [pool.submit(trial, i, flag) for flag in order]
                outcomes.extend(job.result() for job in jobs)
            else:
                outcomes.extend(trial(i, flag) for flag in order)
    if not all(outcomes):
        raise SystemExit("Desktop failure or incomplete workload")
