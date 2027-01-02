"""Review mapped OSM candidates without modifying the official ledger."""

import json
import re
import sys
from pathlib import Path
from zipfile import ZipFile

from survey_tools.facility_sources import hot_url, osm_sites
from survey_tools.hospital_inputs import fingerprint
from survey_tools.hospital_resolution import context, mapped_points, resolve


def verify(path, iso):
    with ZipFile(path) as archive:
        text = archive.read("README.txt").decode()
        date = re.search(r"Snapshot:\s+(\d{4}-\d{2}-\d{2})", text)[1]
        assert "ODC-ODbL" in text
    raw = osm_sites(path, iso, False, lambda: None)
    candidates = [
        dict(x, iso3=iso) for x in mapped_points(raw, hot_url(iso), date, "ODbL-1.0")
    ]
    matches = resolve(candidates)
    assert len(matches["retained"]) == len(candidates)
    # Split a single source only to exercise the spatial index, not for independent verification.
    a = [x for x in candidates if x["location"] == "point"]
    b = [x for x in candidates if x["location"] != "point"]
    linked = list(context(a, b))
    return {
        "iso3": iso,
        "date": date,
        "source": hot_url(iso),
        "sha256": fingerprint(path, lambda: None),
        "mapped_hospital_tags": len(candidates),
        "polygon_sites": len(b),
        "point_sites": len(a),
        "candidates_for_review": len(matches["review"]),
        "nearby_pairs": sum(x["status"] == "nearby evidence only" for x in linked),
        "automatic_merges": len(matches["exact"]),
        "license": "© OpenStreetMap contributors, ODbL 1.0",
    }


if __name__ == "__main__":
    print(
        json.dumps(
            [
                verify(Path(sys.argv[1]) / (iso + ".zip"), iso)
                for iso in ("EGY", "BLZ", "MYS")
            ],
            indent=2,
        )
    )
