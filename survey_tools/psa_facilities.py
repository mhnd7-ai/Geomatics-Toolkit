"""Philippine Statistics Authority PXWeb. Keep education levels separate."""

import json
import re
from datetime import date
from itertools import product

BASE = "https://openstat.psa.gov.ph/PXWeb/api/v1/en/DB/3S/"
HOSPITALS = BASE + "C9/0203E2BNRH0.px"
SCHOOLS = BASE + "C10/0151C2BSCH1.px"
HOSP = ("hospitals", "public_hospitals", "private_hospitals")
STAGES = ("elementary", "junior_high", "senior_high")
EDU = tuple(
    prefix + stage + "_schools"
    for stage in STAGES
    for prefix in ("", "public_", "private_")
)
BEDS = BASE + "C9/0193E2BABC0.px"
CAPACITY = ("authorized_beds", "public_authorized_beds", "private_authorized_beds")
TABLES = {
    "PSA beds": (BEDS, CAPACITY),
    "PSA hospitals": (HOSPITALS, HOSP),
    "PSA schools": (SCHOOLS, EDU),
}


def dimensions(path, school, beds=False):
    doc = json.loads(path.read_bytes())
    dims = doc["variables"]
    names = (
        ["Geolocation", "Level of Education", "Type of School", "School Year"]
        if school
        else ["Region", "Hospitals", "Year"]
    )
    prefix = (
        "TABLE 10.10 Number of Public and Private Schools by Region and Level of Education: SY "
        if school
        else "TABLE 9.18 Number of Regulated Hospitals by Type and by Region: "
    )
    if beds:
        names[0] = "Regions"
        prefix = "TABLE 9.17 Number of Authorized Bed Capacity by Type and by Region: "
    if not doc["title"].startswith(prefix) or [v["code"] for v in dims] != names:
        raise ValueError("Unexpected PSA table")
    for v in dims:
        labels = v["valueTexts"]
        if (
            not labels
            or len(labels) != len(set(labels))
            or v["values"] != list(map(str, range(len(labels))))
        ):
            raise ValueError("Unexpected dimension codes")
    if school and dims[1]["valueTexts"] != [
        "Elementary",
        "Junior High School",
        "Senior High School",
    ]:
        raise ValueError("Education definition changed")
    if dims[-2]["valueTexts"] != [
        "Total",
        "Public" if school else "Government",
        "Private",
    ]:
        raise ValueError("Sector definition changed")
    regions = dims[0]["valueTexts"]
    if (
        len(regions) < 2
        or regions[0] != ("Philippines" if school else "Total Number of Hospitals")
        or any(
            not re.fullmatch(r"[A-Za-z][A-Za-z0-9 .()/-]*", r.lstrip("."))
            for r in regions[1:]
        )
    ):
        raise ValueError("Invalid geography")
    years = []
    for label in dims[-1]["valueTexts"]:
        year = int(label[-4:])
        if (
            label != (f"{year - 1}-{year}" if school else str(year))
            or not 1900 <= year <= date.today().year
        ):
            raise ValueError("Invalid period")
        years.append(year)
    if years != sorted(years):
        raise ValueError("Unordered periods")
    return doc["title"], names, [""] + [s.lstrip(".") for s in regions[1:]], years


def values(path, meta, school, beds=False):
    title, names, regions, years = meta
    data = json.loads(path.read_bytes())
    if [c["code"] for c in data["columns"]] != names + [title]:
        raise ValueError("Mismatched PSA response")
    cells = {}
    for row in data["data"]:
        key = tuple(row["key"])
        (value,) = row["values"]
        if key in cells or not re.fullmatch("[0-9]{1,9}", value):
            raise ValueError("Duplicate or unavailable cell")
        cells[key] = int(value)
    stages = range(3 if school else 1)
    if len(cells) != len(years) * len(regions) * len(stages) * 3:
        raise ValueError("Partial table")
    rows = []
    for y, level in product(range(len(years)), stages):
        columns = []
        for i, area in enumerate(regions):
            prefix = (str(i), str(level)) if school else (str(i),)
            counts = [cells[prefix + (str(j), str(y))] for j in range(3)]
            if counts[0] != counts[1] + counts[2]:
                raise ValueError("Sector mismatch")
            columns.append(counts)
            keys = (
                EDU[level * 3 : level * 3 + 3] if school else CAPACITY if beds else HOSP
            )
            rows.extend((area, years[y], k, v) for k, v in zip(keys, counts))
        if any(col[0] != sum(col[1:]) for col in zip(*columns)):
            raise ValueError("Regional mismatch")
    return rows


def collect_psa(load, put, audit):
    for source, (url, metrics) in TABLES.items():
        school = url == SCHOOLS
        meta = load(
            source + " dimensions",
            url,
            "json",
            lambda p, flag=school, beds=url == BEDS: dimensions(p, flag, beds),
        )
        if not meta:
            continue
        records = load(
            source,
            url,
            "psa_table",
            lambda p, m=meta, flag=school, beds=url == BEDS: values(p, m, flag, beds),
        )
        if not records:
            continue
        receipt = audit["receipts"][source]
        receipt["locator"] = meta[0] + (" (end year, levels overlap)" if school else "")
        if audit["receipts"][source + " dimensions"].get("stale"):
            receipt["stale"] = True
        for key in metrics:
            put(
                key,
                source,
                {("PHL", y): v for a, y, k, v in records if not a and k == key},
            )
        for area, year, key, value in records:
            if area and year == meta[3][-1]:
                audit["regional"].append(
                    {
                        "iso": "PHL",
                        "source": source,
                        "indicator": key,
                        "area": area,
                        "value": value,
                        "year": year,
                    }
                )
