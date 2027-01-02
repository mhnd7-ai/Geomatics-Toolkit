"""External Desktop verdict. The in-process probe cannot observe native teardown."""

import json
import os
import re
import signal
import subprocess
import sys
import time
from pathlib import Path


def verify(folder, code, timeout=False, **stats):
    path = folder / "desktop.txt"
    log = path.read_text(encoding="utf8", errors="replace") if path.exists() else ""
    count = re.search(r"^Ran (\d+) tests? in ", log, re.MULTILINE)
    cleanup = log.endswith("DESKTOP_ASSERTIONS_DONE\nQGIS_ABOUT_TO_QUIT\n")
    cases = int(count[1]) if count else 0
    # A launcher can return its own status after the child reported a fault.
    # Keep the observed code intact, even when the two signals disagree.
    native = folder / "native.log"
    fault = None
    if native.is_file():
        with native.open("rb") as stream:
            for line in stream:
                match = re.search(
                    rb"QGIS died on signal [0-9]+|Fatal Python error: (?:Segmentation fault|Aborted)",
                    line,
                )
                if match:
                    fault = match[0].decode("ascii")
                    break
    passed = bool(
        code == 0
        and not timeout
        and not fault
        and cleanup
        and cases
        and "\nOK\n" in log
    )
    result = dict(
        exit_code=code,
        native_fault=fault,
        timeout=timeout,
        cases=cases,
        cleanup=cleanup,
        passed=passed,
        **stats,
    )
    with (folder / "process.json").open("x", encoding="utf8") as out:
        json.dump(result, out, indent=2)
    print(result, flush=True)
    return passed


def launch(folder, command, seconds):
    if any((folder / name).exists() for name in ("desktop.txt", "process.json")):
        raise FileExistsError("Use a fresh QA_EVIDENCE directory for each launch")
    start = time.monotonic()
    timeout = False
    with (folder / "native.log").open("xb") as out:
        with subprocess.Popen(
            command, stdout=out, stderr=subprocess.STDOUT, start_new_session=True
        ) as child:
            try:
                code = child.wait(timeout=seconds)
            except subprocess.TimeoutExpired:
                timeout = True
                os.killpg(child.pid, signal.SIGTERM)
                try:
                    code = child.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    os.killpg(child.pid, signal.SIGKILL)
                    code = child.wait()
    import resource

    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    return verify(
        folder,
        code,
        timeout,
        seconds=round(time.monotonic() - start, 3),
        maxrss_kib=usage.ru_maxrss,
        cpu_seconds=usage.ru_utime + usage.ru_stime,
    )


if __name__ == "__main__":
    root = Path(os.environ["QA_EVIDENCE"])
    if sys.argv[1] == "--exit-code":  # Windows launcher already waited
        ok = verify(root, int(sys.argv[2]))
    else:
        ok = launch(root, sys.argv[2:], int(sys.argv[1]))
    sys.exit(0 if ok else 1)
