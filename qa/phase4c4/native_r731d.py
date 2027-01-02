"""Read embedded text only. Compare consecutive publication metadata with frozen registry."""

import hashlib
import json
import resource
import sys
import time
from pathlib import Path

from survey_tools.hospital_extract import extract_file
from survey_tools.hospital_patterns import identity
from survey_tools.hospital_templates import VERIFIED
from survey_tools.ocr_engine import pdf_length

root, name, url, iso = sys.argv[1:]
p = Path(root) / (name + ".pdf")
start = time.monotonic()
cpu = time.process_time()
try:
    rows = list(extract_file(p, iso3=iso, source=url, ocr="geometry"))
    error = None
except ValueError as e:
    rows = []
    error = str(e)
assert all(r["review"] == "required" and r["method"].startswith("pdf") for r in rows)
print(
    json.dumps(
        {
            "name": name,
            "iso": iso,
            "url": url,
            "sha": hashlib.sha256(p.read_bytes()).hexdigest(),
            "pages": pdf_length(p),
            "eligible": [
                t["family"]
                for t in VERIFIED
                if iso == t["iso"] and list(identity(url)) == t["source"]
            ],
            "elapsed": round(time.monotonic() - start, 3),
            "cpu": round(
                time.process_time()
                - cpu
                + resource.getrusage(-1).ru_utime
                + resource.getrusage(-1).ru_stime,
                3,
            ),
            "rss": resource.getrusage(0).ru_maxrss,
            "child": resource.getrusage(-1).ru_maxrss,
            "error": error,
            "rows": rows,
        }
    )
)
