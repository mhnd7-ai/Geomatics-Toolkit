"""Run in both packaged QGIS hosts. No network or survey files needed."""

import json
import tempfile
from pathlib import Path
from unittest.mock import patch

from qgis.core import Qgis

from survey_tools.coverage_refresh import ledger, update
from survey_tools.hospital_evidence import directory


def hospitals():
    base = Path(__file__).resolve().parents[2] / "docs/phase4/hospitalA/matrix"
    rows = json.loads((base / "hospital_matrix.json").read_text(encoding="utf8"))
    matrix = {r["iso3"]: r for r in rows}
    assert len(rows) == len(matrix) == 195
    assert sum(r["hospitals"] != "" for r in rows) == 88
    assert {
        x["iso3"] for x in rows if x["status"] == "legacy publication snapshot"
    } == {"TUV", "KIR"}
    for code, n in {
        "EGY": 1830,
        "JPN": 8060,
        "DEU": 2908,
        "USA": 6120,
        "BRA": 6610,
        "AUS": 1337,
    }.items():
        assert int(matrix[code]["hospitals"]) == n
    assert (
        matrix["HTI"]["hospitals"] == ""
        and matrix["HTI"]["directory_count"] == directory()["HTI"] == 103
    )
    with (
        tempfile.TemporaryDirectory() as tmp,
        patch("survey_tools.geo_store.transfer", side_effect=AssertionError("Network")),
    ):
        root = Path(tmp)
        update(root, root / "cache", lambda: None, metric="hospitals", offline=True)
        with ledger(root / "statistics.sqlite") as db:
            values = [
                json.loads(r[0]) for r in db.execute("SELECT payload FROM current")
            ]
        lookup = {(r["iso3"], r["area"]): r["value"] for r in values}
        assert lookup["EGY", "Cairo"] == 371 and lookup["EGY", "Alexandria"] == 137
        for iso, n, total in (("EGY", 27, 1830), ("ZWE", 10, 223), ("VUT", 6, 6)):
            parts = [v for (code, area), v in lookup.items() if code == iso and area]
            assert len(parts) == n and sum(parts) == lookup[iso, ""] == total
        assert lookup["KEN", ""] == 912 and lookup["CUB", ""] == 150
        assert ("HTI", "") not in lookup
        for iso, size, n in (("BDI", 18, 149), ("TZA", 31, 676)):
            parts = [v for (c, a), v in lookup.items() if c == iso and a]
            assert len(parts) == size and sum(parts) == lookup[iso, ""] == n
        assert lookup["TZA", "Dar es Salaam"] == 76
        assert lookup["BDI", "Bujumbura-Mairie"] == 39  # Table 4.04, 2020. 47 is the quarantined 2023 value.
        assert lookup["ZMB", ""] == 212
        print(
            "Hospital-B 31 Tanzania regions, 18 Burundi provinces and Zambia passed",
            flush=True,
        )
    print(
        "Hospital-A",
        Qgis.QGIS_VERSION,
        "195 rows, six continents, offline ledger and regional controls passed",
        flush=True,
    )
