"""Additional facility indicators. No conversions to facility counts."""

import json
from datetime import date

FIELDS = {
    "SCHBSP.1.WCOMPUT": "primary_schools_computers_pct",
    "SCHBSP.1.WWATA": "primary_schools_drinking_water_pct",
    "SCHBSP.1.WWASH": "primary_schools_handwashing_pct",
    "SCHBSP.1.WTOILA": "primary_schools_single_sex_sanitation_pct",
    "SCHBSP.1.WINFSTUDIS": "primary_schools_disability_access_pct",
    "DEVICES00": "hospitals_per_100000",
    "SCHBSP.1.WELEC": "primary_schools_electricity_pct",
    "SCHBSP.1.WINTERN": "primary_schools_internet_pct",
}


def parse(path, code):
    who = code == "DEVICES00"
    obj = json.loads(path.read_bytes())
    if obj.get("@odata.nextLink"):
        raise ValueError("Paged response")
    data, notes = {}, {}
    for row in obj["value" if who else "records"]:
        if who:
            if (
                row["IndicatorCode"] != code
                or row["SpatialDimType"] != "COUNTRY"
                or row["TimeDimType"] != "YEAR"
                or any(row.get(f"Dim{i}") for i in range(1, 4))
            ):
                raise ValueError("Unexpected hospital series")
            iso, year, value = row["SpatialDim"], row["TimeDim"], row["NumericValue"]
            notes[iso, year] = row.get("Comments") or ""
        else:
            if row["indicatorId"] != code:
                raise ValueError("Unexpected UIS indicator")
            if row["magnitude"]:
                continue
            iso, year, value = row["geoUnit"], row["year"], row["value"]
            notes[iso, year] = row.get("qualifier") or ""
        if (
            type(year) is not int
            or not 1900 <= year <= date.today().year
            or type(value) not in (float, int)
            or not 0 <= value <= (100000 if who else 100)
            or (iso, year) in data
        ):
            raise ValueError("Invalid or duplicate observation")
        data[iso, year] = value
    if not data:
        raise ValueError("Empty series")
    return data, notes


def integrate(load, put, results):
    for code, metric in FIELDS.items():
        url = (
            "https://ghoapi.azureedge.net/api/DEVICES00"
            if code == "DEVICES00"
            else f"https://api.uis.unesco.org/api/public/data/indicators?indicator={code}&start=2008"
        )
        series = load(code, url, "json", lambda p, c=code: parse(p, c))
        if not series and code.startswith("SCHBSP."):
            # Same provider, definition and start year. Retry via a bounded date range.
            series = load(
                code,
                url + f"&end={date.today().year}",
                "json",
                lambda p, c=code: parse(p, c),
            )
        if series:
            values, notes = series
            put(metric, code, values)
            for iso, row in results.items():
                note = notes.get((iso, row.get(metric + "_year")))
                if note:
                    row[metric + "_note"] = note
