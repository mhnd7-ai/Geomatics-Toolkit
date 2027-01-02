"""Linux QA only. Run on an extracted plugin with local D PDFs. No label access."""

import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
MANIFEST = HERE.parents[1] / "docs/phase4/hospitalE1R731D/blind.json"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--worker", type=Path)
    parser.add_argument(
        "--trace-d1b",
        action="store_true",
        help="Collect model calls and structural recovery events",
    )
    parser.add_argument("--version", choices=("340", "344"), required=True)
    args = parser.parse_args()
    env = dict(os.environ)
    env.pop("SURVEY_DOCUMENT_PYTHON", None)
    base = args.out / args.version
    work = base / "input"
    work.mkdir(parents=True, exist_ok=False)
    manifest = json.loads(MANIFEST.read_bytes())
    for name in [
        "IND",
        "JPN",
        "ESP",
        "DEB",
        "MEX",
        "IRL",
        "AUS",
        "EGY",
        "TZA",
        "BDI",
        "STP",
    ]:
        original = (args.inputs / (name + ".pdf")).resolve(strict=True)
        if (
            name in manifest
            and hashlib.sha256(original.read_bytes()).hexdigest() != manifest[name][2]
        ):
            raise ValueError("Different source: " + name)
        (work / original.name).symlink_to(original)
    for name in ("IND", "AUS"):
        target = work / ("scan" + name + ".pdf")
        subprocess.run(
            [sys.executable, HERE / "scan_r731d.py", work / (name + ".pdf"), target],
            check=True,
            env=env,
        )
        manifest["scan" + name][2] = hashlib.sha256(target.read_bytes()).hexdigest()
    (work / "blind.json").write_text(json.dumps(manifest), encoding="utf8")
    for mode in ("hist", "light", "ai"):
        if mode == "ai":
            if not args.worker:
                continue
            env["SURVEY_DOCUMENT_PYTHON"] = str(args.worker.absolute())
        dest = base / mode
        dest.mkdir()
        if mode == "hist":
            for iso in ("EGY", "TZA", "BDI", "STP"):
                subprocess.run(
                    [
                        sys.executable,
                        HERE / "measure_r72.py",
                        work,
                        iso,
                        "processing",
                        dest / (iso + "-processing.json"),
                    ],
                    check=True,
                    env=env,
                )
        else:
            for name in [
                "IND",
                "JPN",
                "ESP",
                "DEB",
                "MEX",
                "IRL",
                "AUS",
                "scanIND",
                "scanAUS",
            ]:
                subprocess.run(
                    [
                        sys.executable,
                        HERE / ("run_d1b.py" if args.trace_d1b else "run_r731d.py"),
                        work,
                        name,
                        dest,
                    ],
                    check=True,
                    env=env,
                )


if __name__ == "__main__":
    main()
