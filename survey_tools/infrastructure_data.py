"""Official infrastructure series, registry counts and reviewed yearbooks."""

import json
import re
from collections import Counter, defaultdict
from datetime import date
from html.parser import HTMLParser

from .health_data import BANK, number
from .service_codes import CODES
from .service_feeds import BH, QA
from .service_publications import snapshot

UGC = {
    sector: f"https://www.ugc.gov.bd/universities/{sector}-universities"
    for sector in ("public", "private")
}
PCBS = "https://www.pcbs.gov.ps/media/qyhjk3jc/book2758.pdf"
RWA = "https://www.moh.gov.rw/fileadmin/user_upload/Moh/Publications/Reports/new_annual_Report/Annual_Statistical_Booklet_Fiscal_Year_2023-2024_Final_10102025.pdf"
MOSQUE = QA + "number-and-types-of-mosques-according-to-municipality/exports/json"
BAHRAIN = "https://www.data.gov.bh/api/explore/v2.1/catalog/datasets/05a-religious-domain-5a/exports/json"
ACCESS = {
    "EG.ELC.ACCS.ZS": "electricity_access_pct",
    "SH.H2O.BASW.ZS": "basic_drinking_water_pct",
    "SH.STA.BASS.ZS": "basic_sanitation_pct",
}
RWA_TYPES = (1280, 508, 127, 113, 43, 34, 31, 27, 14, 13, 10, 9, 6, 4, 3, 3, 1)
RWA_AREAS = {"Kigali City": 375, "East": 498, "North": 409, "South": 473, "West": 471}
PSE_HOSP = {2021: (89, 54, 35, 29, 60), 2022: (93, 58, 35, 29, 64)}
PSE_EDU = {
    2019: (3037, 1820, 1217),
    2020: (3074, 1851, 1223),
    2021: (3107, 1873, 1234),
    2022: (3142, 1900, 1242),
    2023: (3190, 1919, 1271),
}


def hospital_tables(include, put, audit):
    if include("Rwanda MOH"):
        if sum(RWA_TYPES) != sum(RWA_AREAS.values()) or sum(RWA_TYPES) != 2226:
            raise ValueError("Rwanda control mismatch")
        total = sum(RWA_TYPES[i] for i in (5, 8, 11, 12, 13, 14))
        audit["receipts"]["Rwanda MOH"] = {
            "url": RWA,
            "retrieved": "2026-12-30T10:55:58+00:00",
            "cache": "bundled_snapshot",
            "alternative": True,
            "stale": False,
            "sha256": "4ae176ac84cf263b62d424e21c75c24603884e3b668f7cbd51017ffa9c2b056a",
            "locator": "FY 2023/24 Figure 25. Sum of six hospital types, all 17 types reconcile with table 10.",
        }
        put("hospitals", "Rwanda MOH", {("RWA", 2024): total})
    if include("Palestine PCBS"):
        if any(n != a + b or n != g + v for n, a, b, g, v in PSE_HOSP.values()):
            raise ValueError("Hospital control mismatch")
        audit["receipts"]["Palestine PCBS"] = snapshot(
            PCBS,
            "Yearbook 2026 section 1.3. National totals absent for 2023–25. Historical counts only.",
            PSE_HOSP,
        )
        put(
            "hospitals",
            "Palestine PCBS",
            {("PSE", y): r[0] for y, r in PSE_HOSP.items()},
        )


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.payloads = []

    def handle_starttag(self, tag, attrs):
        attr = dict(attrs)
        if tag == "div" and attr.get("id") == "app" and "data-page" in attr:
            self.payloads.append(json.loads(attr["data-page"]))


def university_ids(path, sector):
    parser = Page()
    parser.feed(path.read_text(encoding="utf8"))
    parser.close()
    (doc,) = parser.payloads
    data = doc["props"]
    if (
        doc["component"] != "Frontend/UniversityList"
        or data["category"]["slug"] != sector + "-universities"
    ):
        raise ValueError("Wrong UGC sector")
    ids = set()
    slugs = set()
    for row in data["universities"]:
        if (
            type(row["id"]) is not int
            or row["id"] <= 0
            or row["id"] in ids
            or not row["slug"]
            or row["slug"] in slugs
        ):
            raise ValueError("Ambiguous UGC registration")
        ids.add(row["id"])
        slugs.add(row["slug"])
    if len(ids) < (55 if sector == "public" else 105):
        raise ValueError("Short UGC register")
    return ids


def access(path, code, check):
    meta, rows = json.loads(path.read_bytes())
    if meta["pages"] != 1 or meta["total"] != len(rows) or str(meta["sourceid"]) != "2":
        raise ValueError("Partial WDI response")
    data = defaultdict(dict)
    for i, r in enumerate(rows):
        if i % 512 == 0:
            check()
        if r["indicator"]["id"] != code:
            raise ValueError("Series changed")
        iso = r["countryiso3code"]
        if iso not in CODES or r["value"] is None:
            continue
        year = int(r["date"])
        value = number(r["value"])
        if value > 100 or not 1960 <= year <= date.today().year or year in data[iso]:
            raise ValueError("Invalid percentage or period")
        data[iso][year] = value
    if len(data) < 150:
        raise ValueError("Short international series")
    return data


def qatar(path):
    rows = defaultdict(dict)
    kinds = {
        "Forood Mosque": "forood",
        "Gumma Mosque": "gumma",
        "Eid Mosque": "eid",
        "Private Mosque": "private",
        "Temporary Building": "temporary",
    }
    for r in json.loads(path.read_bytes()):
        year = int(r["year"])
        if year < 2017:
            continue
        area = r["municipality"]
        key = area, kinds[r["type_of_mosque"]]
        if (
            not re.fullmatch("[A-Za-z -]{2,44}", area)
            or key in rows[year]
            or year > date.today().year
        ):
            raise ValueError("Ambiguous mosque row")
        rows[year][key] = number(r["number"], True)
    if not rows or any(
        len(v) != 40 or len({a for a, _ in v}) != 8 for v in rows.values()
    ):
        raise ValueError("Incomplete municipal cross-tab")
    return rows


def mosques(path):
    values = {}
    for r in json.loads(path.read_bytes()):
        if r["item"] != "Mosques":
            continue
        year = int(r["year"])
        if not 1900 <= year <= date.today().year or year in values:
            raise ValueError("Ambiguous publication")
        values[year] = number(r["value"], True)
    if len(values) < 7:
        raise ValueError("Short mosque series")
    return values


def tourism(path, hotels):
    seen = set()
    groups = defaultdict(Counter)
    for r in json.loads(path.read_bytes()):
        uid = number(r["n"], True)
        area = r["governorate"]
        if (
            uid in seen
            or area not in {"CAPITAL", "NORTHERN", "SOUTHERN", "MUHARRAQ"}
            or r["type"] != ("HOTELS AND APARTMENTS" if hotels else "RESTAURANTS")
        ):
            raise ValueError("Invalid registry row")
        seen.add(uid)
        category = "restaurants_cafes"
        if hotels:
            if r["subtype"] == "APARTMENTS":
                category = "apartments"
            elif re.fullmatch(r"(?:[1-5] STAR|OTHER) HOTELS", r["subtype"]):
                category = "hotels"
            else:
                raise ValueError("Unknown lodging category")
        groups[category][area] += 1
    if len(seen) < (700 if hotels else 2000) or seen != set(range(1, len(seen) + 1)):
        raise ValueError("Partial tourism list")
    return groups


def collect(wanted, read, add, series, receipts, check, reviews):
    from .civic_services import grouped

    if wanted("PSE"):
        source = "PCBS education"
        receipts[source] = snapshot(
            PCBS,
            "Education and Culture. Basic and secondary schools, ending years. Excludes Israeli municipal and education authority schools. Missing national years after 2023.",
            PSE_EDU,
        )
        if any(t != a + b for t, a, b in PSE_EDU.values()):
            raise ValueError("Stage mismatch")
        for i, k in enumerate(("schools", "basic_schools", "secondary_schools")):
            series("PSE", k, source, {y: r[i] for y, r in PSE_EDU.items()})
    if wanted("BGD"):
        sectors = {}
        for sector, url in UGC.items():
            name = "Bangladesh UGC " + sector
            ids = read(
                name, [(url, "official_page", lambda p, s=sector: university_ids(p, s))]
            )
            if ids:
                sectors[sector] = ids
        if len(sectors) == 2 and sectors["private"] & sectors["public"]:
            reviews.append(
                ("BGD", "universities", None, None, None, "Shared UGC identifiers")
            )
        else:
            for sector, ids in sectors.items():
                add(
                    "BGD",
                    "registry_" + sector + "_universities",
                    len(ids),
                    "Bangladesh UGC " + sector,
                    "government registry",
                )
    if wanted("BHR"):
        name = "Bahrain Religious Domain"
        values = read(name, [(BAHRAIN, "json", mosques)])
        if values:
            series("BHR", "mosques", name, values)
        for slug in ("hotels-apartments", "restaurants-cafes"):
            name = "Bahrain " + slug
            data = read(
                name,
                [
                    (
                        BH + slug + "/exports/json",
                        "json",
                        lambda p, s=slug: tourism(p, s == "hotels-apartments"),
                    )
                ],
            )
            for key, counts in (data or {}).items():
                grouped("BHR", "registry_" + key, counts, name, "governorate", add)
    if wanted("QAT"):
        name = "Qatar places of worship"
        table = read(name, [(MOSQUE, "json", qatar)])
        if table:
            year = max(table)
            for (area, kind), n in sorted(table[year].items()):
                add(
                    "QAT",
                    "mosque_table_" + kind,
                    n,
                    name,
                    "official administrative statistics",
                    year,
                    area,
                    "municipality",
                )
    for code, metric in ACCESS.items():
        check()
        name = "World Bank " + code
        primary = BANK.format(code)
        fallback = primary.replace(
            "?format=json&per_page=20000", "?per_page=20000&format=json"
        )
        result = read(
            name,
            [
                (url, "json", lambda p, c=code: access(p, c, check))
                for url in (primary, fallback)
            ],
        )
        for iso, values in (result or {}).items():
            series(iso, metric, name, values, "international estimate")


def needs(rows, today):
    """Auditable next-refresh priorities. Never promote registry entries into totals."""
    from .stat_offices import INDIRECT, OFFICES

    for r in rows:
        code = r["iso3"]
        row = {
            "iso3": code,
            "country": r["country"],
            "reference": OFFICES.get(code) or INDIRECT.get(code),
            "direct_office": code in OFFICES,
        }
        for metric in ("hospitals", "schools", "universities", *ACCESS.values()):
            y = r.get(metric + "_year")
            if r.get(metric) in ("", None):
                status = "missing"
            elif not y:
                status = "undated"
            elif int(y) < today - 5:
                status = "over five years"
            else:
                status = "dated"
            row[metric] = status
        yield row
