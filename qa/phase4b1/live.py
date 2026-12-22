"""Opt in only. Start with an empty cache and replay using controls.py offline."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "phase4b"))
import controls as flow
from survey_tools import geo_store
from unittest.mock import patch
from qgis.core import QgsApplication
import hashlib
import json

original = geo_store.transfer
calls = []


def record(url, *args, **kwargs):
    result = original(url, *args, **kwargs)
    calls.append(hashlib.sha256(url.encode()).hexdigest())
    print("download", url.split("/")[2], calls[-1], flush=True)
    return result


class Online(flow.Dialog):
    def __init__(self, *args):
        super().__init__(*args)
        self.offline.setChecked(False)


if __name__ == "__main__":
    cache, dest = map(Path, sys.argv[1:3])
    assert not cache.exists() and not dest.exists() and 0 < len(sys.argv[5:]) <= 12
    dest.mkdir()
    app = flow.app = QgsApplication([], True)
    app.initQgis()
    flow.Dialog = Online
    with patch.object(geo_store, "transfer", record):
        flow.run(cache, dest, 0, 1)
    assert calls
    print(json.dumps(calls))
    app.exitQgis()
