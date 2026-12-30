"""Multi-sector discovery, authority-aware reporting and conservative record counts."""

import csv
import re
from collections import Counter, defaultdict

from .coverage_editions import EDITIONS
from .health_data import retrieve
from .service_feeds import MUNICIPAL, QA, SCHOOL, WD, feeds
from .service_publications import (
    ARCH,
    JURL,
    NCES,
    TURL,
    UNI,
    nces,
    public_tables,
    snapshot,
)

from .hospital_sources import WORLD_BANK
OFFICIAL = "official national statistics"
REGISTER = "government registry"
COMMUNITY = "community inventory"
QCAT = QA.rstrip("/") + "?where=search%28%22schools%22%29&limit=100"


def school_catalog(path):
    from .hospital_updates import records

    choices = {}
    for row in records(path):
        tag = row["dataset_id"]
        meta = row["metas"]["default"]
        for slug in (SCHOOL, MUNICIPAL):
            if not re.fullmatch(
                re.escape(slug) + r"(?:[-_](?:20\d\d[-_])?20\d\d)?", tag
            ):
                continue
            expect = {
                "year",
                "level_of_education",
                "type_of_school",
                "number_of_schools",
            }
            if slug == MUNICIPAL:
                expect.add("municipality")
            if meta[
                "publisher"
            ] != "Ministry of Education and Higher Education" or not expect <= {
                f["name"] for f in row["fields"]
            }:
                continue
            if slug not in choices or choices[slug][0] < meta["modified"]:
                choices[slug] = (meta["modified"], tag, meta["records_count"])
    if len(choices) != 2:
        raise ValueError("Missing paired school releases")
    return choices


def check_years(national, local):
    totals = defaultdict(Counter)
    sectors = defaultdict(Counter)
    places = defaultdict(Counter)
    for (year, _, stage, kind), n in national.items():
        totals[year][stage, kind] += n
    for (year, place, stage, kind), n in local.items():
        sectors[year][stage, kind] += n
        places[year][place] += n
    for year in sorted(totals.keys() | sectors.keys()):
        ok = totals[year] == sectors[year] and len(places[year]) == 8
        yield year, sum(totals[year].values()), places[year], ok


def collect_services(cache, audit, check, country="", history=None):
    countries = {r["iso"]: r for r in audit["countries"]}
    rows = audit["service_rows"] = []
    reviews = audit["service_review"] = []
    receipts = audit["receipts"]

    def wanted(iso):
        return iso in countries and (not country or iso == country)

    def read(name, routes):
        value, info = retrieve(cache, routes, audit["failures"], check)
        if info:
            receipts[name] = info
        return value

    def add(iso, metric, value, source, scope, year=None, area="", level="national"):
        if not wanted(iso):
            return
        rows.append((iso, metric, value, source, scope, year, area, level))

    def series(iso, metric, source, data, scope=OFFICIAL):
        if not data or not wanted(iso):
            return
        if history is not None:
            history.extend((iso, metric, y, v, source) for y, v in sorted(data.items()))
        latest = max(data)
        add(iso, metric, data[latest], source, scope, latest)

    if wanted("JOR"):
        key = "Jordan education"
        receipts[key] = snapshot(
            JURL,
            "Tables 13.1.1 and 13.2.10, school year ending 2025 and university series",
            [UNI, 4094, 55, 161, 3393],
        )
        add("JOR", "schools", 4094 + 55 + 161 + 3393, key, OFFICIAL, 2025)
        add("JOR", "private_schools", 3393, key, OFFICIAL, 2025)
        add("JOR", "public_schools", 4094 + 55, key, OFFICIAL, 2025)
        add("JOR", "unrwa_schools", 161, key, OFFICIAL, 2025)
        years = dict(enumerate(UNI, 2002))
        public = {y: 8 if y < 2006 else 10 if y < 2025 else 15 for y in years}
        for metric, values in (
            ("universities", years),
            ("public_universities", public),
            ("private_universities", {y: n - public[y] for y, n in years.items()}),
        ):
            series("JOR", metric, key, values)
        reviews.append(
            (
                "JOR",
                "universities",
                2025,
                51,
                36,
                "Published jump from 2024. Verify scope before trend analysis.",
            )
        )
    if wanted("TUR"):
        receipts["TurkStat museums"] = snapshot(
            TURL, "2025 ministry, private, national palaces", [220, 426, 18]
        )
        add("TUR", "museums", 220 + 426 + 18, "TurkStat museums", OFFICIAL, 2025)
        add("TUR", "private_museums", 426, "TurkStat museums", OFFICIAL, 2025)
        receipts["Turkish culture ministry"] = {
            "url": ARCH,
            "retrieved": "2026-12-30",
            "cache": "bundled_snapshot",
            "alternative": True,
            "sha256": "90de80370726adc0fef0b798be58ee00ad757c61933c0020f8ef9413eac59f8b",
            "locator": "2025 archaeological sites by grade including mixed and pending",
        }
        add(
            "TUR",
            "archaeological_sites",
            17749 + 910 + 4052 + 3510 + 680,
            "Turkish culture ministry",
            OFFICIAL,
            2025,
        )

    for iso, pub in (("MYS", "DOSM"), ("PAK", "PBS")):
        if wanted(iso):
            tag = pub + " education"
            release = read(
                tag,
                [
                    (
                        EDITIONS[pub][3],
                        "health_pdf",
                        lambda p, c=iso: public_tables(p, c, check),
                    )
                ],
            )
            if release:
                receipts[tag]["locator"] = (
                    (
                        "3.1 government and aided schools"
                        if iso == "MYS"
                        else "6.2 and 6.5, public only, school year end"
                    )
                    + " | "
                    + release[1]
                )
                series(iso, "public_universities", tag, release[0])
                if iso == "PAK":
                    add(
                        iso,
                        "public_schools",
                        108532 + 16356 + 13765,
                        tag,
                        OFFICIAL,
                        2024,
                    )
                else:
                    add(
                        iso,
                        "government_and_aided_primary_schools",
                        7776,
                        tag,
                        OFFICIAL,
                        2024,
                    )
                    add(
                        iso,
                        "government_and_aided_secondary_schools",
                        2457,
                        tag,
                        OFFICIAL,
                        2024,
                    )
    if wanted("USA"):
        data = read("NCES 214.10", [(NCES, "zip", lambda p: nces(p, check))])
        if data:
            receipts["NCES 214.10"]["locator"] = (
                "Elementary and secondary, end year. Includes rounded private estimates."
            )
            for i, metric in enumerate(
                ("schools", "public_schools", "private_schools")
            ):
                series(
                    "USA",
                    metric,
                    "NCES 214.10",
                    {y: v[i] for y, v in data.items()},
                    "official estimate",
                )
    catalog = (
        read("Qatar education catalogue", [(QCAT, "json", school_catalog)])
        if wanted("QAT")
        else None
    )
    raw = {}
    for name, iso, routes in feeds():
        check()
        if iso and not wanted(iso):
            continue
        if name.startswith("Qatar ") and catalog:
            slug = SCHOOL if name == "Qatar schools" else MUNICIPAL
            _stamp, tag, size = catalog[slug]
            base, kind, parse = routes[0]

            def checked(p, parser=parse, n=size):
                values = parser(p)
                if len(values) != n:
                    raise ValueError("Catalogue and release disagree")
                return values

            routes = [(QA + tag + "/exports/json", kind, checked)]
            if tag != slug:
                routes.append((base, kind, parse))
        data = read(name, routes)
        if data is None:
            continue
        if name in WD:
            receipts[name]["locator"] = (
                "Wikidata direct P31/P17. Entity records, no active status guarantee."
            )
            for code, n in data.items():
                add(code, name, n, name, COMMUNITY)
        elif name == "UNESCO WHC":
            by_country, count, unassigned = data
            audit["world_heritage"] = {"distinct": count, "unassigned_ids": unassigned}
            for code, counts in by_country.items():
                add(
                    code,
                    "world_heritage_properties",
                    sum(counts.values()),
                    name,
                    "UNESCO register",
                )
                add(
                    code,
                    "world_heritage_cultural",
                    counts["Cultural"],
                    name,
                    "UNESCO register",
                )
        elif name.startswith("Bahrain "):
            slug = name.split()[1]
            key = "registry_" + (
                "universities"
                if slug.startswith("universities")
                else slug.replace("-", "_")
            )
            add(iso, key, len(data), name, REGISTER)
            for area, n in Counter(s["region"] for s in data).items():
                add(iso, key, n, name, REGISTER, None, area, "governorate")
        elif iso == "FRA":
            receipts[name]["locator"] = (
                "Unique UAI IDs in Ecole, Collège, Lycée, excluding region 00"
            )
            from .civic_services import french_schools

            french_schools(data, add)
        elif iso == "IND":
            for key, value in data.items():
                add(
                    iso,
                    key,
                    value,
                    name,
                    REGISTER,
                    2026 if name == "India ASI" else None,
                )
        else:
            raw[name] = data
    from .civic_services import collect_civic

    collect_civic(wanted, read, add, series, receipts, check)
    from .infrastructure_data import collect

    collect(wanted, read, add, series, receipts, check, reviews)
    if len(raw) == 2:
        verified = {}
        for year, n, areas, ok in check_years(
            raw["Qatar schools"], raw["Qatar municipalities"]
        ):
            if not ok:
                reviews.append(
                    (
                        "QAT",
                        "public_school_level_records",
                        year,
                        n,
                        sum(areas.values()),
                        "Municipal or sector mismatch",
                    )
                )
                continue
            verified[year] = n
            latest = areas
        series("QAT", "public_school_level_records", "Qatar schools", verified)
        if verified:
            for area, n in sorted(latest.items()):
                add(
                    "QAT",
                    "public_school_level_records",
                    n,
                    "Qatar municipalities",
                    "official administrative statistics",
                    max(verified),
                    area,
                    "municipality",
                )
    elif raw:
        reviews.append(
            ("QAT", "public_school_level_records", None, None, None, "Incomplete pair")
        )

    from .coverage_matrix import NAMES
    from .psa_facilities import EDU

    index = {i: {"iso3": i, "country": NAMES[i]} for i in countries if wanted(i)}
    for iso, line in index.items():
        r = countries[iso]
        for metric in ("schools", "hospitals", *EDU):
            if metric in r:
                line.update(
                    {
                        metric: r[metric],
                        metric + "_year": r[metric + "_year"],
                        metric + "_publisher": r[metric + "_source"],
                        metric + "_scope": "international compilation"
                        if r[metric + "_source"]
                        in ("OECD", "WHO Europe HFA_471", "CIS-Stat", WORLD_BANK)
                        else OFFICIAL,
                        metric + "_cache": receipts.get(r[metric + "_source"], {}).get(
                            "cache", ""
                        ),
                    }
                )
    for iso, key, n, source, scope, year, area, level in rows:
        if not area:
            line = index[iso]
            line[key] = n
            if scope in (OFFICIAL, "official estimate", "international estimate"):
                line[key + "_year"] = year
                line[key + "_publisher"] = source
                line[key + "_scope"] = scope
                line[key + "_cache"] = receipts.get(source, {}).get("cache", "")
    for iso, line in index.items():
        if line.get("wd_conflicting_universities"):
            reviews.append(
                (
                    iso,
                    "universities",
                    None,
                    line["wd_conflicting_universities"],
                    None,
                    "Both public and private tags. Do not sum.",
                )
            )
        if (
            "registry_hospitals" in line
            and "hospitals" in line
            and line["registry_hospitals"] != line["hospitals"]
        ):
            reviews.append(
                (
                    iso,
                    "hospitals",
                    line["hospitals_year"],
                    line["hospitals"],
                    line["registry_hospitals"],
                    "Registry locations have different scope",
                )
            )
    from .infrastructure_data import needs

    audit["services"] = list(index.values())
    audit["refresh_priorities"] = list(
        needs(audit["services"], int(audit["as_of"][:4]))
    )


def service_observations(audit, countries):
    from .coverage_matrix import observation

    for iso, key, n, source, scope, year, area, level in audit.get("service_rows", ()):
        row = observation(audit, countries[iso], key, source, n, year)
        row.update(
            area=area, area_name=area, administrative_level=level, source_category=scope
        )
        if source == "OurAirports":
            row.update(
                license="OurAirports public domain",
                validation_status="directory records only",
            )
        elif scope == COMMUNITY:
            row.update(
                license="Wikidata CC0", validation_status="community records only"
            )
        if year is None:
            row["snapshot_date"] = row["retrieval_date"][:10]
        yield row


def write_services(stage, audit):
    if "services" not in audit:
        return
    rows = audit["services"]
    priority = audit.get("refresh_priorities")
    if priority:
        with (stage / "refresh_priorities.csv").open(
            "w", encoding="utf-8-sig", newline=""
        ) as f:
            export = csv.DictWriter(f, list(priority[0]), lineterminator="\n")
            export.writeheader()
            export.writerows(priority)
    core = [
        "iso3",
        "country",
        "hospitals",
        "schools",
        "universities",
        "public_universities",
        "private_universities",
        "museums",
        "archaeological_sites",
    ]
    fields = core + sorted(set().union(*(r.keys() for r in rows)) - set(core))
    from .coverage_matrix import LEVEL

    with (stage / "service_regions.csv").open(
        "w", encoding="utf-8-sig", newline=""
    ) as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(
            ["iso3", "indicator", "value", "source", "scope", "year", "area", "level"]
        )
        writer.writerows(r for r in audit["service_rows"] if r[6])
        for rec in audit["regional"]:
            if rec["source"] in (
                "Jordan DOS 2025",
                "Kemenkes",
                "PSA schools",
                "PSA hospitals",
                "SingStat MOE regions",
            ):
                writer.writerow(
                    [
                        rec["iso"],
                        rec["indicator"],
                        rec["value"],
                        rec["source"],
                        "official administrative statistics",
                        rec["year"],
                        rec["area"],
                        LEVEL[rec["source"]],
                    ]
                )
    with (stage / "services195.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    with (stage / "service_review.csv").open(
        "w", encoding="utf-8-sig", newline=""
    ) as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["iso3", "metric", "year", "value", "comparison", "reason"])
        w.writerows(audit["service_review"])
