import sys
from pathlib import Path

from survey_tools.coverage_world import OECD
from survey_tools.geo_store import Cache
from survey_tools.hospital_tables import retrieve

online = None
for offline in (False, True):
    c = Cache(Path(sys.argv[1]), offline=offline)
    data = retrieve(
        c,
        OECD,
        "sdmx-csv",
        lambda: None,
        publisher="OECD",
        definition="All ownership unscaled hospital count",
        columns={
            "iso3": "REF_AREA",
            "year": "TIME_PERIOD",
            "category": "OWNERSHIP_TYPE",
            "value": "OBS_VALUE",
        },
        categories={"_T": "total"},
        required={
            "MEASURE": "H",
            "UNIT_MEASURE": "HSPTL",
            "UNIT_MULT": "",
            "STATISTICAL_OPERATION": "_Z",
            "HEALTH_FUNCTION": "_Z",
            "CARE_TYPE": "_Z",
            "MEDICAL_TECH": "_Z",
            "HEALTH_CARE_PROVIDER": "_Z",
        },
    )
    if not offline:
        online = data
    else:
        assert [(x["iso3"], x["year"], x["value"]) for x in data] == [
            (x["iso3"], x["year"], x["value"]) for x in online
        ]
    print(offline, len(data), len({r["iso3"] for r in data}), data[0])
