"""Civic directories and dated education releases. Never infer ownership from names."""

import csv
import json
import re
from collections import Counter, defaultdict
from urllib.parse import quote

from .coverage_editions import EDITIONS, REVIEWED
from .service_feeds import BH, ISO2

EGY = "https://mohesr.gov.eg/allnews/" + quote(
    "في-ذكرى-ثورة-30-يونيو-منظومة-التعليم-العالي-والبحث-العلمي-تشهد-تطورًا-غير-مسبوق-خلال-13-عامًا-2013–2026"
)
HK = "https://internationalschools.edb.gov.hk/en/about/statistics.html"
AIR = "https://davidmegginson.github.io/ourairports-data/airports.csv"
BHR_EXTRA = {
    "historical-sites": {"HISTORICAL PLACES", "FORTS"},
    "sports-facilities": {"SPORTS CLUB", "SPORTS CENTERS", "SPORT FACILITIES"},
    "training-institutes-and-centers": {"TRAINING INSTITUTES"},
    "handicraft-centers": {"HANDICRAFT CENTERS"},
    "cinemas": {"CINEMA"},
    "youth-centers": {"YOUTH CENTERS"},
}
REGISTER = "government registry"
LOCAL = "official administrative statistics"


def grouped(iso, key, values, source, level, add):
    add(iso, key, sum(values.values()), source, REGISTER)
    for area, n in sorted(values.items()):
        add(iso, key, n, source, REGISTER, None, area, level)


def french_schools(data, add):
    groups = defaultdict(Counter)
    for (region, owner, stage), n in data.items():
        groups["registry_schools"][region] += n
        sector = {"Public": "public", "Privé": "private"}.get(owner, "unspecified")
        kind = {
            "Ecole": "ecole",
            "Collège": "college",
            "Lycée": "lycee",
            "Mixed": "mixed_stage",
        }[stage]
        groups[f"registry_{sector}_{kind}"][region] += n
    for key, counts in groups.items():
        grouped("FRA", key, counts, "France education", "region", add)


def bahrain_counts(path, slug):
    seen = set()
    counts = Counter()
    for row in json.loads(path.read_bytes()):
        uid = row["n"]
        area = row["governorate"]
        if (
            uid in seen
            or uid != int(uid)
            or uid <= 0
            or row["subtype"] not in BHR_EXTRA[slug]
            or area not in {"CAPITAL", "NORTHERN", "SOUTHERN", "MUHARRAQ"}
        ):
            raise ValueError("Invalid civic record")
        seen.add(uid)
        counts[area] += 1
    if len(counts) < 3 or seen != set(range(1, len(seen) + 1)):
        raise ValueError("Incomplete Bahrain directory")
    return counts


def airports(path, check):
    seen = set()
    national = Counter()
    scheduled = Counter()
    cities = Counter()
    with path.open(encoding="utf-8-sig", newline="") as f:
        for i, row in enumerate(csv.DictReader(f)):
            if i % 512 == 0:
                check()
            if row["type"] not in ("small_airport", "medium_airport", "large_airport"):
                continue
            uid = row["id"]
            if (
                not uid.isdecimal()
                or uid in seen
                or row["scheduled_service"] not in ("yes", "no")
            ):
                raise ValueError("Duplicate or malformed airport")
            seen.add(uid)
            code = row["iso_country"]
            iso = ISO2.get(code)
            if not iso:
                continue
            national[iso] += 1
            if row["scheduled_service"] == "yes":
                scheduled[iso] += 1
                name = " ".join(row["municipality"].split())
                region = row["iso_region"]
                if name and re.fullmatch(code + r"-[A-Za-z0-9-]+", region):
                    cities[iso, region + " / " + name] += 1
    if len(national) < 170 or sum(national.values()) < 40000 or len(cities) < 3000:
        raise ValueError("Incomplete airport list")
    return national, scheduled, cities


def hk_schools(path):
    raw = " ".join(re.sub("<[^>]+>", " ", path.read_text(encoding="utf8")).split())
    rows = re.findall(
        r"(20\d\d)/(\d\d) All schools (\d+) Primary school (\d+) Secondary school (\d+) Primary cum secondary school (\d+) Special school (\d+)",
        raw,
    )
    if len(rows) != 1:
        raise ValueError("Ambiguous release")
    year, end, total, *sectors = map(int, rows[0])
    from datetime import date

    if (
        year + 1 > date.today().year
        or (year + 1) % 100 != end
        or sum(sectors) != total
        or total < 1
    ):
        raise ValueError("School reconciliation failed")
    return year + 1, [total, *sectors]


def egypt_universities(path):
    plain = " ".join(re.sub("<[^>]+>", " ", path.read_text(encoding="utf8")).split())
    pattern = r"الجامعات الحكومية من 23 إلى (\d+) جامعة، والجامعات الخاصة من 23 إلى (\d+) جامعة، والجامعات الأهلية من 4 إلى (\d+) جامعة، كما استحدثت الجامعات التكنولوجية لأول مرة لتصل إلى (\d+) جامعة بحلول عام 2026"
    values = set(re.findall(pattern, plain))
    if values != {("28", "36", "32", "14")}:
        raise ValueError("Unreviewed university bulletin")
    return tuple(map(int, values.pop()))


def collect_civic(wanted, read, add, series, receipts, check):
    if wanted("EGY"):
        source = "Egypt MOHESR"
        actual = read(source, [(EGY, "official_page", egypt_universities)])
        if actual is None:
            receipts[source] = {
                "url": EGY,
                "cache": "bundled_snapshot",
                "alternative": True,
                "stale": False,
                "retrieved": "2026-12-30T10:31:12+00:00",
                "sha256": "271caaf8f3b8046eb457a74342039e64a5b4679c4a90bf77106d2fa654f1f655",
                "locator": "June 30 review, 2013–2026. Selected categories only. The wider institution count includes other types.",
            }
        for metric, n in zip(
            (
                "public_universities",
                "private_universities",
                "ahliyya_universities",
                "technological_universities",
            ),
            actual or (28, 36, 32, 14),
        ):
            series("EGY", metric, source, {2026: n})
    if wanted("BRN"):
        source = "Brunei MOE"
        receipts[source] = {
            "url": EDITIONS["Brunei DEPS"][3],
            "cache": "bundled_snapshot",
            "alternative": True,
            "stale": False,
            "retrieved": REVIEWED["Brunei DEPS"][1],
            "sha256": REVIEWED["Brunei DEPS"][0],
            "locator": "DEPS 2024 tables 14.1–2. Includes vocational and tertiary institutions.",
        }
        for key, values, areas in (
            ("schools", [252, 256, 255, 256, 259], [166, 37, 42, 14]),
            ("public_schools", [175, 176, 175, 175, 175], [103, 24, 36, 12]),
            ("private_schools", [77, 80, 80, 81, 84], [63, 13, 6, 2]),
        ):
            if sum(areas) != values[-1]:
                raise ValueError("District mismatch")
            series("BRN", key, source, dict(enumerate(values, 2020)))
            for area, n in zip(
                ("Brunei Muara", "Belait", "Tutong", "Temburong"), areas
            ):
                add("BRN", key, n, source, LOCAL, 2024, area, "district")
        for key, n in zip(
            (
                "public_preprimary_primary_preparatory",
                "public_secondary",
                "public_vocational",
                "public_tertiary",
                "private_preprimary_primary_secondary",
                "private_vocational",
                "private_tertiary",
            ),
            (121, 40, 9, 5, 75, 4, 5),
        ):
            series("BRN", key + "_institutions", source, {2024: n})
    if wanted("CHN"):
        source = "Hong Kong EDB"
        table = read(source, [(HK, "official_page", hk_schools)])
        if table:
            year, values = table
            for kind, n in zip(
                ("", "primary_", "secondary_", "combined_", "special_"), values
            ):
                add(
                    "CHN",
                    "international_" + kind + "schools",
                    n,
                    source,
                    LOCAL,
                    year,
                    "Hong Kong",
                    "region",
                )
    if wanted("BHR"):
        for slug in BHR_EXTRA:
            check()
            name = "Bahrain " + slug
            counts = read(
                name,
                [
                    (
                        BH + slug + "/exports/json",
                        "json",
                        lambda p, s=slug: bahrain_counts(p, s),
                    )
                ],
            )
            if counts:
                grouped(
                    "BHR",
                    "registry_" + slug.replace("-", "_"),
                    counts,
                    name,
                    "governorate",
                    add,
                )
    source = "OurAirports"
    data = read(source, [(AIR, "airports_csv", lambda p: airports(p, check))])
    if data:
        receipts[source]["locator"] = (
            "Small, medium and large airport records only. City rows limited to scheduled service with a named municipality."
        )
        for key, counts in zip(
            ("directory_airports", "directory_scheduled_airports"), data[:2]
        ):
            for code, n in sorted(counts.items()):
                add(code, key, n, source, "community directory")
        for (code, area), n in sorted(data[2].items()):
            add(
                code,
                "directory_scheduled_airports",
                n,
                source,
                "community directory",
                None,
                area,
                "municipality",
            )
