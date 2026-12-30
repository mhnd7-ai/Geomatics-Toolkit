"""Singapore MOE via SingStat. Mixed-level schools are a separate category."""

import json
from collections import Counter
from datetime import date

NATIONAL = "d_d8b56a22a5c4d3c6de405155da27601f"
REGIONS = "d_bdf12c8b14453f3ce847fac94cce4a3c"
API = "https://data.gov.sg/api/action/datastore_search?resource_id="
STAGES = {
    "Primary Schools": "primary_schools",
    "Secondary Schools": "secondary_schools",
    "Mixed Level Schools": "mixed_level_schools",
    "Pre-University": "pre_university_schools",
}
METRICS = ("schools", *STAGES.values())
ZONES = {"Central", "North", "West", "North-East", "East"}
MOE = "SingStat MOE"
REGIONAL = "SingStat MOE regions"


def records(path, resource):
    doc = json.loads(path.read_bytes())
    data = doc["result"]
    rows = data["records"]
    if (
        doc["success"] is not True
        or data["resource_id"] != resource
        or not rows
        or data["total"] != len(rows)
    ):
        raise ValueError("Incomplete school table")
    return rows


def count(value):
    if not str(value).isascii() or not str(value).isdigit():
        raise ValueError("Missing school count")
    return int(value)


def national(path):
    levels = {}
    for row in records(path, NATIONAL):
        label = row["DataSeries"]
        if label.startswith("        "):
            continue
        key = "schools" if label == "Total" else STAGES[label.strip()]
        if key in levels:
            raise ValueError("Duplicate stage")
        levels[key] = row
    years = sorted(int(y) for y in levels["schools"] if y.isdigit())
    if not years or years[-1] > date.today().year or set(levels) != set(METRICS):
        raise ValueError("Unexpected years or stages")
    result = {}
    for year in years:
        values = {k: count(r[str(year)]) for k, r in levels.items()}
        if values["schools"] != sum(values[k] for k in STAGES.values()):
            raise ValueError("Stage mismatch")
        result[year] = values
    return result


def planning(path, year, expected):
    stage = sector = None
    sectors, parts = {}, {}
    for row in records(path, REGIONS):
        text = row["DataSeries"]
        label = text.strip()
        indent = len(text) - len(text.lstrip())
        value = count(row[str(year)])
        if indent == 0:
            stage = STAGES[label]
            if value != expected[stage] or stage in sectors:
                raise ValueError("Regional table differs from national count")
            sectors[stage] = {}
            sector = None
        elif indent == 4 and stage and label not in sectors[stage]:
            sector = label
            sectors[stage][sector] = value
            parts[stage, sector] = {}
        elif (
            indent == 8
            and sector
            and label in ZONES
            and label not in parts[stage, sector]
        ):
            parts[stage, sector][label] = value
        else:
            raise ValueError("Unrecognized school hierarchy")
    totals = {stage: Counter() for stage in STAGES.values()}
    for stage, counts in totals.items():
        if sum(sectors[stage].values()) != expected[stage]:
            raise ValueError("School sector mismatch")
        for sector, value in sectors[stage].items():
            group = parts[stage, sector]
            if sum(group.values()) != value:
                raise ValueError("Planning region mismatch")
            counts.update(group)
    return totals


def collect_schools(load, put, audit):
    annual = load(MOE, API + NATIONAL + "&limit=100", "json", national)
    if not annual:
        return
    for metric in METRICS:
        put(metric, MOE, {("SGP", year): row[metric] for year, row in annual.items()})
    latest = max(annual)
    zones = load(
        REGIONAL,
        API + REGIONS + "&limit=500",
        "json",
        lambda p: planning(p, latest, annual[latest]),
    )
    if not zones:
        return
    for zone in sorted(ZONES):
        values = {k: v[zone] for k, v in zones.items() if zone in v}
        values["schools"] = sum(values.values())
        audit["regional"].extend(
            {
                "iso": "SGP",
                "area": zone,
                "source": REGIONAL,
                "year": latest,
                "indicator": key,
                "value": v,
            }
            for key, v in values.items()
        )
