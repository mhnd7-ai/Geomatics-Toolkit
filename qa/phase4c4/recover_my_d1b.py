"""Online QA. Force only the first route down, repeat with network disabled."""

import json
import tempfile
from pathlib import Path

from survey_tools.geo_store import Cache
from survey_tools.health_data import DIGEST, MOH, MY_PARQUET, NetworkError, malaysia


class Outage(Cache):
    def fetch(self, url, *args, **kw):
        if url == MOH:
            raise NetworkError("Controlled outage")
        return super().fetch(url, *args, **kw)


with tempfile.TemporaryDirectory() as t:
    for offline in (False, True):
        x = malaysia(
            Outage(Path(t), download_mb=24, offline=offline), 2020, 20, lambda: None
        )
        e = x["rows"][0]["evidence"]
        print(
            json.dumps(
                {
                    "simulated_csv_outage": True,
                    "offline": offline,
                    "states": len(x["rows"]),
                    "public_beds": sum(r["value"] for r in x["rows"]),
                    "evidence": e,
                    "failures": x["failures"],
                }
            ),
            flush=True,
        )
        assert len(x["rows"]) == 16 and e["url"] == MY_PARQUET and e["sha256"] == DIGEST
