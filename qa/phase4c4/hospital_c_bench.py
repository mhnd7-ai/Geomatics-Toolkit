"""Linux streaming extraction benchmark, synthetic records. Run each size separately."""

import json
import resource
import sys
import tempfile
import time
from pathlib import Path

from survey_tools.hospital_extract import extract_file


def measure(n):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "input.csv"
        with path.open("w", encoding="utf8") as f:
            print("Area,Year,Hospitals,Beds", file=f)
            for i in range(n):
                print(f"Area{i},2024,{i % 10},400", file=f)
        start = time.monotonic()
        rows = extract_file(path, iso3="EGY", source="Synthetic fixture")
        for i, row in enumerate(rows, 1):
            assert (
                row["area"] == "Area" + str(i - 1)
                and row["value"] == (i - 1) % 10
                and row["year"] == 2024
            )
        assert n == i
        print(
            json.dumps(
                {
                    "rows": n,
                    "seconds": time.monotonic() - start,
                    "rss_KiB": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                    "bytes": path.stat().st_size,
                }
            )
        )


if __name__ == "__main__":
    measure(int(sys.argv[1]))
