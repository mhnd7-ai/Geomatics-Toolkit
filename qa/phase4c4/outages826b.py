"""PYTHONPATH=<A or B root> python qa/phase4c4/outages826b.py CACHE"""

import sys
from pathlib import Path

from survey_tools.coverage_world import collect
from survey_tools.geo_store import Cache, GeoError


class Replay:
    def __init__(self, cache, blocked):
        self.cache = cache
        self.blocked = blocked

    def fetch(self, url, *args, **kwargs):
        if any(host in url for host in self.blocked):
            raise GeoError("Injected upstream outage")
        read = getattr(self.cache, "read_series", self.cache.fetch)
        return read(url, *args, **kwargs)


if __name__ == "__main__":
    local = Cache(Path(sys.argv[1]), offline=True, download_mb=50)
    missing = ["/Publication/Pdf/", "nhm.tn.gov.in"]
    for exclusions in ([], missing, [*missing, "fcsc.gov.ae"]):
        report = collect(Replay(local, exclusions), lambda: None)
        print(
            exclusions,
            report["coverage"]["hospitals"],
            len(report["regional"]),
            report["receipts"].get("FCSC", {}).get("cache"),
            len(report["failures"]),
            flush=True,
        )
