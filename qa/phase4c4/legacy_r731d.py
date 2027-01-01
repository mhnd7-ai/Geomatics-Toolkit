"""Render the historical selected-page fixture without its text layer."""

import hashlib
import json
import sys
from pathlib import Path

from measure_r72 import CASES, DOCUMENTS, SOURCE, URLS
from raster_r731b import raster

root, out = map(Path, sys.argv[1:])
manifest = {}
for iso, (pages, _) in CASES.items():
    path = root / (iso + ".pdf")
    assert hashlib.sha256(path.read_bytes()).hexdigest() == DOCUMENTS.get(
        iso, SOURCE["sha256"]
    )
    for p in pages:
        name = iso + str(p)
        target = out / (name + ".pdf")
        raster(path, p, target)
        manifest[name] = [
            iso,
            URLS.get(iso, SOURCE["url"]),
            hashlib.sha256(target.read_bytes()).hexdigest(),
        ]
(out / "legacy.json").write_text(json.dumps(manifest))
