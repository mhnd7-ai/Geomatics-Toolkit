"""Independent controls for the Ministry PDF and labeled synthetic identity pairs."""

import json
import re
import sys
from pathlib import Path

from hospital_c_validation import score

from survey_tools.health_validation import run_tool
from survey_tools.hospital_inputs import fingerprint
from survey_tools.hospital_national import DOCUMENTS, RECORDS
from survey_tools.hospital_resolution import resolve


def malaysia(path):
    sha = fingerprint(path, lambda: None)
    assert sha == DOCUMENTS["MYS"]
    text = run_tool("pdftotext", "-f", "2", "-l", "2", "-layout", str(path), "-")
    assert "Healthcare Facilities, 2023" in text
    # Match the Number column with its adjacent Official Bed value to anchor
    # the correct panel on this multi-column fold-out.
    labels = {
        "MOH": ("Hospital", "40,348"),
        "Army": ("Army Hospital", "652"),
        "University": ("University Hospital", "4,484"),
        "Licensed private": ("Hospital", "18,779"),
    }
    values = {}
    for key, (row, beds) in labels.items():
        (count,) = re.findall(r"\b" + row + r"\s+(\d+)\s+" + beds + r"\b", text)
        values[key] = int(count)
    assert values["MOH"] + 11 == 149
    assert sum(values.values()) == RECORDS["Malaysia Ministry of Health"][2]
    return {"sha256": sha, "page": 2, "year": 2023, "number_column": values}


def synthetic():
    site = {
        "provider": "QA",
        "iso3": "EGY",
        "name": "الشفاء",
        "lon": 30,
        "lat": 30,
        "issuer": "QA",
        "site_identifier": True,
        "admin": "A",
        "facility_id": "001",
    }
    cases = [
        (True, {}, {"name": "Shifa"}),
        (
            True,
            {"facility_id": None, "license_number": "L"},
            {"facility_id": None, "license_number": "L"},
        ),
        (False, {}, {"facility_id": "002"}),
        (False, {}, {"issuer": "other"}),
        (False, {}, {"admin": "B"}),
        (False, {}, {"site_identifier": False}),
        (False, {}, {"lon": 31}),
        (True, {}, {"facility_id": None, "aliases": ["الشفاء"]}),
    ]
    expected = []
    predicted = []
    for i, (same, a, b) in enumerate(cases):
        if same:
            expected.append(i)
        result = resolve([{**site, **a, "uid": "a"}, {**site, **b, "uid": "b"}])
        if result["exact"]:
            predicted.append(i)
        if same and not result["exact"]:
            assert result["review"]
    return {
        "synthetic_pair_count": len(cases),
        "automatic_merge": score(expected, predicted),
    }


if __name__ == "__main__":
    print(
        json.dumps(
            {"MYS": malaysia(Path(sys.argv[1]).absolute()), "identity": synthetic()},
            indent=2,
        )
    )
