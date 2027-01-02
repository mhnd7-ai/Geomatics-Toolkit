"""Optional country audit. Catalogue leads never update official statistics."""
import csv
from datetime import date
import json
import re

from .coverage_world import COUNTRIES, summary
from .health_data import retrieve

HDX = "https://data.humdata.org/api/3/action/package_search?q=title%3A"
QUERIES = {
    "schools": "schools",
    "education": "%22Education%20Facilities%22",
    "hospitals": "hospitals",
    "health": "%22Health%20Facilities%22",
}
MOE = "https://storage.data.gov.my/education/schools_district.csv"


def report_url(iso):
    return ("https://production-raw-data-api.s3.amazonaws.com/ISO3/"
            f"{iso}/education_facilities/hotosm_{iso.lower()}_education_facilities_report.html")


def clean(value):
    text = " ".join((value or "").split())[:250]
    return "'" + text if text.startswith(("=", "+", "-", "@")) else text


def catalogue(path, query):
    doc = json.loads(path.read_bytes())
    data = doc["result"]
    items = data["results"]
    if (doc["success"] is not True or data["count"] != len(items)
            or len({item["name"] for item in items}) != len(items)):
        raise ValueError("Incomplete or duplicate catalogue")
    rows = []
    for item in items:
        slug = item["name"]
        if not re.fullmatch("[a-z0-9_-]{2,120}", slug) or item.get("private"):
            continue
        org = (item.get("organization") or {}).get("name", "")
        groups = {g["name"].upper() for g in item.get("groups") or []}
        for iso in sorted(groups.intersection(COUNTRIES)):
            mapped = slug.startswith("hotosm_")
            if mapped and not (
                query == "education" and org == "hot" and not item.get("archived")
                and slug == f"hotosm_{iso.lower()}_education_facilities"
                and any(r.get("url") == report_url(iso) and r.get("format") == "HTML"
                        for r in item.get("resources") or [])
            ):
                continue
            rows.append(dict(iso3=iso, query=query, publisher=clean(org),
                             declared_source=clean(item.get("dataset_source")),
                             status="mapped_only" if mapped else
                             "archive_review" if item.get("archived") else "review_only",
                             url="https://data.humdata.org/dataset/" + slug))
    return rows


def malaysia(path):
    """Compare state and district rollups independently for each government stage."""
    types = {"primary": "Sekolah Rendah Kerajaan", "secondary": "Sekolah Menengah Kerajaan"}
    years = {}
    with path.open(encoding="utf-8-sig") as stream:
        for row in csv.DictReader(stream):
            stage = row["stage"]
            if stage == "tertiary":
                continue
            year = date.fromisoformat(row["date"]).year
            key = (stage, row["state"], row["district"])
            values = years.setdefault(year, {})
            if (types[stage] != row["type"] or year > date.today().year or key in values
                    or not row["schools"].isascii() or not row["schools"].isdigit()
                    or not all(key)):
                raise ValueError("Invalid school observation")
            values[key] = int(row["schools"])
    year = max(years)
    values = years[year]
    states = {s for _, s, _ in values} - {"Malaysia"}
    if len(states) != 16:
        raise ValueError("Incomplete state coverage")
    for stage in types:
        total = values[stage, "Malaysia", "All Districts"]
        if total != sum(values[stage, s, "All Districts"] for s in states):
            raise ValueError("National mismatch")
        for state in states:
            parts = [v for (k, s, d), v in values.items()
                     if k == stage and state == s and d != "All Districts"]
            if not parts or sum(parts) != values[stage, state, "All Districts"]:
                raise ValueError("District mismatch")
    return [dict(iso3="MYS", year=year, state=clean(s), district=clean(d),
                 stage=k, government_schools=v, source=MOE)
            for (k, s, d), v in sorted(values.items()) if s != "Malaysia" or d == "All Districts"]


def discover(cache, audit, check, reports=False, *, education_only=False, country=""):
    def read(name, url, kind, parse):
        value, receipt = retrieve(cache, [(url, kind, parse)], audit["failures"], check)
        if receipt:
            audit["receipts"][name] = receipt
        return value

    leads = {}
    for query, term in QUERIES.items():
        if education_only and query != "education":
            continue
        url = HDX + term + "&rows=1000"
        rows = read("Discovery " + query, url, "json", lambda p, q=query: catalogue(p, q))
        for row in rows or []:
            leads.setdefault((row["iso3"], row["url"]), row)
    audit["facility_leads"] = [leads[k] for k in sorted(leads)]
    if not education_only:
        from .official_watch import watch
        watch(cache,audit,check)
        audit["government_schools"] = read("Malaysia MOE", MOE, "schools_csv", malaysia) or []
    mapped = {r["iso3"] for r in leads.values() if r["status"] == "mapped_only"}
    for row in audit["countries"]:
        iso = row["iso"]
        if iso in mapped and (not country or country == iso):
            url = row["education_report"] = report_url(iso)
            if reports:
                result = read("Education HOT " + iso, url, "hot_summary",
                              lambda p, code=iso: summary(p, code))
                row.update(result or {})


def write_discovery(stage, audit):
    if "facility_counts" in audit:
        from .coverage_matrix import observations
        from .psa_facilities import TABLES
        from .singapore_schools import MOE, REGIONAL
        data = [r for r in observations(audit) if r["value"] is not None and
                (r["publisher"] in (*TABLES, MOE, REGIONAL, "Malaysia MOE", "DBE ZA")
                 or r["source_category"] == "facility inventory")]
    else:
        data = []
    if data:
        with (stage / "facility_counts.csv").open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, list(data[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(data)
    for name in ("facility_leads", "government_schools", "official_watch"):
        rows = audit.get(name)
        if rows:
            with (stage / (name + ".csv")).open("w", encoding="utf-8-sig", newline="") as f:
                writer = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
                writer.writeheader()
                writer.writerows(rows)
