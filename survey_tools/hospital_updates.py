"""Verified editions and narrow official feeds. Never sum incomplete sectors."""

import json
import re
from datetime import date

from .geo_store import filehash
from .health_data import number

CATALOG = "https://www.data.gov.bh/api/explore/v2.1/catalog/datasets?where=search%28%22hospitals%22%29&limit=100"
BAHRAIN = "https://www.data.gov.bh/api/explore/v2.1/catalog/datasets/31-nhra-number-of-hospitals-by-sectors-health-units/records?limit=100"
QATAR = "https://www.data.gov.qa/api/explore/v2.1/catalog/datasets/health-care-facility-classification-by-type-2024/records?limit=100"
# Published totals keyed by edition digest, including period semantics.
PDF = {
    "CIS-Stat": (
        "https://new.cisstat.org/documents/124986/1181486/sb_population2024.pdf/fd1f5bbc-1346-3824-9e8f-4b13ff551642?t=1770115831344",
        "8680c0285ddf809ff3a2292d8565c85487841e9e47cb8ac2855d919f0f20c3ba",
        "Table 3.1, pp.73–74, end-year inpatient institutions",
        2025,
        {
            "AZE": {2023: 338, 2024: 350},
            "BLR": {2023: 569, 2024: 564},
            "KGZ": {2023: 193, 2024: 186},
            "RUS": {2023: 5177, 2024: 5044},
            "TJK": {2023: 534, 2024: 608},
        },
    ),
    "Armstat": (
        "https://www.armstat.am/file/article/armenia_2026_5.pdf",
        "72ef0fc889f81f64ced81053f25e0bca513a40d5912815bce8c60a21b9d4f959",
        "Health, number of hospitals, year end",
        2026,
        {"ARM": {2023: 125, 2024: 119, 2025: 117}},
    ),
    "Geostat": (
        "https://www.geostat.ge/media/72306/INDICATORS-OF-HEALTH-CARE---%282024%29.pdf",
        "555785c1796c4872baf923b9eb4b54bc708e551e2b9306f0d4edf24e61be220c",
        "Indicators of health care p.2",
        2025,
        {"GEO": {2024: 239}},
    ),
    "Kazakhstan BNS": (
        "https://stat.gov.kz/upload/iblock/b04/4sue4c25cb98rufaisgr80z860rz13nd/%D0%95-03-%D0%93%20%28%D0%B0%D0%BD%D0%B3%29.pdf",
        "343bbab8ea81f25236dd28e0f1cc38f239b8dcd11a18e92ca9b3c3a749563bee",
        "Yearbook table 3.16, year end",
        2025,
        {"KAZ": {2020: 773, 2021: 773, 2022: 818, 2023: 872, 2024: 830}},
    ),
    "Uzbekistan Statistics Agency": (
        "https://stat.uz/img/eng_zdravookhraneniya_2024-ch_p65538.pdf",
        "c6ff0365a54fc28d3e38492001afa2ca1bb3b7d81abcbea9694b0b1d474d30a0",
        "Number of hospitals, January 1 (including unallocated)",
        None,
        {"UZB": {2020: 1205, 2024: 1432}},
    ),
    "Oman MOH": (
        "https://www.moh.gov.om/media/lnwjoogy/health-facts-2024.pdf",
        "e398dd06bc309c7b694002d96e4437d0ef4ae15c399301136b1f286375512c04",
        "Health Facts, National total, No. of Hospitals",
        None,
        {"OMN": {2022: 91, 2023: 92, 2024: 94}},
    ),
}
NATIONAL = (set(PDF) - {"CIS-Stat"}) | {"Qatar Open Data", "Bahrain NHRA", "Lai Chau government"}


def records(path):
    data = json.loads(path.read_bytes())
    if not data["results"] or len(data["results"]) != data["total_count"]:
        raise ValueError("Partial official release")
    return data["results"]


QATAR_INDEX = "https://www.data.gov.qa/api/explore/v2.1/catalog/datasets?where=search%28%22health%20care%20facility%22%29&limit=100"


def discover_qatar(path):
    choices = []
    for row in records(path):
        code = row["dataset_id"]
        match = re.fullmatch(
            "health-care-facility-classification-by-type-(20[0-9]{2})", code
        )
        meta = row["metas"]["default"]
        if (
            match
            and 2024 <= int(match[1]) <= date.today().year
            and meta.get("publisher") == "Ministry of Public Health"
            and 0 < meta["records_count"] <= 100
            and {"year", "health_care_facility_classification", "number_of_facilities"}
            <= {r["name"] for r in row["fields"]}
        ):
            choices.append((code, meta["records_count"], meta["modified"]))
    code, size, modified = max(choices)
    return {
        "url": QATAR.replace("health-care-facility-classification-by-type-2024", code),
        "expected": size,
        "modified": modified,
    }


def discover_bahrain(path):
    (item,) = [r for r in records(path) if r["dataset_id"] == BAHRAIN.split("/")[-2]]
    meta = item["metas"]["default"]
    if meta["publisher"] != "National Health Regulating Authority":
        raise ValueError("Publisher changed")
    return {"modified": meta["modified"], "expected": meta["records_count"]}


def sectors(path, iso, expected=None):
    rows = records(path)
    if expected and len(rows) != expected:
        raise ValueError("Unexpected number of rows")
    groups = {}
    field, count = (
        ("sector", "value")
        if iso == "BHR"
        else ("health_care_facility_classification", "number_of_facilities")
    )
    government = "Government Hospitals" if iso == "BHR" else "Governmental Hospitals"
    for r in rows:
        year = int(r["year"])
        label = " ".join(r[field].split())
        if not 1900 <= year <= date.today().year or label in groups.setdefault(
            year, {}
        ):
            raise ValueError("Invalid sector or year")
        if "hospital" in label.lower() and label not in (
            government,
            "Private Hospitals",
        ):
            raise ValueError("Unreviewed hospital sector")
        groups[year][label] = number(r[count], True)
    result = {}
    for year, group in groups.items():
        if iso == "BHR" and year == 2015 and government not in group:
            # The register has no government hospital observation for this year.
            continue
        public, private = group[government], group["Private Hospitals"]
        for key, value in (
            ("hospitals", public + private),
            ("public_hospitals", public),
            ("private_hospitals", private),
        ):
            result.setdefault(key, {})[iso, year] = value
    if not result:
        raise ValueError("No complete year")
    return result


VIETNAM = "https://laichau.gov.vn/tin-tuc-su-kien/chuyen-de/tin-trong-nuoc/bo-y-te-trien-khai-cong-tac-y-te-nam-2025.html"


def vietnam(path):
    text = " ".join(re.sub("<[^>]+>", " ", path.read_text(encoding="utf8")).split())
    matches = re.findall(r"Tính đến tháng 10/2024, cả nước có (\d\.\d{3}) bệnh viện, trong đó có (\d+) bệnh viện ngoài công lập", text)
    if matches != [("1.645", "384")]:
        raise ValueError("Unreviewed Vietnam hospital bulletin")
    return {("VNM", 2024): 1645}


def modernize(load, put, audit, check):
    publisher = "Lai Chau government"
    data = load(publisher, VIETNAM, "official_page", vietnam)
    if data:
        audit["receipts"][publisher]["locator"] = "October 2024 nationwide, including 384 non-public hospitals"
        put("hospitals",publisher,data)

    for publisher, (url, digest, locator, publication, series) in PDF.items():

        def parse(path, pin=digest, values=series):
            if filehash(path, check) != pin:
                raise ValueError("Unreviewed edition")
            return {
                (iso, y): n for iso, points in values.items() for y, n in points.items()
            }

        data = load(publisher, url, "health_pdf", parse)
        if data:
            audit["receipts"][publisher].update(
                locator=locator, publication_year=publication
            )
            put("hospitals", publisher, data)
    bahrain = load("Bahrain catalogue", CATALOG, "json", discover_bahrain)
    qatar = load("Qatar hospital catalogue", QATAR_INDEX, "json", discover_qatar)
    for publisher, iso, url in [
        ("Bahrain NHRA", "BHR", BAHRAIN),
        ("Qatar Open Data", "QAT", QATAR),
    ]:
        info = bahrain if iso == "BHR" else qatar
        previous = url
        url = info.get("url", url)
        expected = info.get("expected")
        data = load(
            publisher, url, "json", lambda p, c=iso, n=expected: sectors(p, c, n)
        )
        recovered = False
        if not data and url != previous:
            data = load(publisher, previous, "json", lambda p, c=iso: sectors(p, c))
            recovered = bool(data)
        if data:
            receipt = audit["receipts"][publisher]
            receipt["locator"] = "Derived total: government + private hospitals only"
            if recovered:
                receipt.update(alternative=True, cache="prior edition")
            else:
                receipt["revision_date"] = info.get("modified")
            for metric, values in data.items():
                put(metric, publisher, values)
