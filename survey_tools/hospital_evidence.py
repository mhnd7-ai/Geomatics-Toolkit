"""Reviewed editions. Period inventories never enter a single-year statistical series."""

from .geo_store import filehash

PAHO = "https://www.paho.org/sites/default/files/InformationSystemsandInformationTechnologyinHealth.pdf"
BANK = "https://documents1.worldbank.org/curated/en/"
# Publisher files retrieved on the review date, not a synthetic digest of a row.
REVIEW = "2026-12-30"
DIRECTORY = "PAHO hospital directory"
# Table 10, printed p.58. ISO, total, without information system, with system.
# Retain out-of-scope territories ONLY for reconciliation, including historical ANT.
GROUPS = (
    (96, "TCA 1 0 1 BHS 5 1 4 PRI 90 20 70"),
    (
        616,
        "GLP 10 4 6 URY 111 45 66 PER 443 180 263 CRI 33 14 19 ANT 11 5 6 BMU 2 1 1 MTQ 6 3 3",
    ),
    (
        13630,
        "PRY 236 121 115 MEX 3033 1603 1430 COL 1053 618 435 BRA 6124 3786 2338 CHL 385 241 144 ARG 2780 1801 979 LCA 6 4 2 SUR 13 9 4",
    ),
    (
        1963,
        "SLV 77 54 23 HND 89 66 23 PAN 55 41 14 GTM 145 109 36 VEN 348 271 77 VIR 23 18 5 ECU 299 240 59 NIC 78 66 12 CUB 243 206 37 BOL 385 327 58 DOM 213 183 30 BRB 8 7 1",
    ),
    (177, "BLZ 10 9 1 HTI 103 99 4 TTO 64 63 1"),
    (
        84,
        "AIA 2 2 0 ATG 3 3 0 VGB 2 2 0 DMA 1 1 0 GRD 5 5 0 GUY 35 35 0 JAM 31 31 0 MSR 1 1 0 KNA 3 3 0 VCT 1 1 0",
    ),
)


def directory(groups=GROUPS):
    result = {}
    with_system = 0
    for subtotal, text in groups:
        tokens = iter(text.split())
        observed = 0
        for iso, n, without, equipped in zip(
            tokens, tokens, tokens, tokens, strict=True
        ):
            if iso in result or int(n) <= 0 or int(n) != int(without) + int(equipped):
                raise ValueError("Inconsistent directory row")
            result[iso] = int(n)
            observed += int(n)
            with_system += int(equipped)
        if subtotal != observed:
            raise ValueError("Directory subtotal mismatch")
    if sum(result.values()) != 16566 or with_system != 6267:
        raise ValueError("Directory checksum mismatch")
    return result


# Period = year of observation, directory span or report date as explicitly typed.
# Only observations may feed the annual national series.
KENYA = "Kenya Master Facility List"
KENYA_LEVELS = ((360, 405, 119, 884), (14, 4, 5, 23), (5, 0, 0, 5))


def hospital_levels(levels):
    if len(levels) != 3 or any(sum(r[:3]) != r[3] for r in levels):
        raise ValueError("Unbalanced hospital levels")
    count = sum(r[3] for r in levels)
    if 10683 + 2167 + count != 13762:
        raise ValueError("Facility total mismatch")
    return count


EDITIONS = {
    KENYA: (
        "https://www.labourmarket.go.ke/media/resources/Final_Kenya_HLMA_Report_2023_v8.pdf",
        "4b6b2666908b803681af9d1c82d6b6c3c7f56a1659b0ba7df1b07be8c1669343",
        "observation",
        "2022",
        "Kenya HLMA Table 2, derived KEPH L4+L5+L6. Hospital rows reconcile by ownership and level. All-facility ownership footer inconsistent by five, excluded.",
        {"KEN": hospital_levels(KENYA_LEVELS)},
    ),
    DIRECTORY: (
        PAHO,
        "c189400927902e8181a80d7231330f2e6a5e8ed185eb928d790edaa999646f82",
        "directory",
        "1996-1997",
        "PAHO Table 10 p.58, hospitals registered by country in the 1996-97 directory. Completeness unknown.",
        directory(),
    ),
    "PAHO Cuba": (
        "https://www.paho.org/sites/default/files/2025-01/ecp-cuba-2023-2027.pdf",
        "e53a0355c157ec49a2d1d184a6b96e0c108b6e0204f26d8d0e20974634522c9a",
        "observation",
        "2022",
        "Country cooperation strategy PDF p.20, hospitales only. Excludes polyclinics and beds.",
        {"CUB": 150},
    ),
    "World Bank Vanuatu": (
        BANK
        + "716131528786888780/pdf/Vanuatu-Health-financing-systems-assessment-spend-better.pdf",
        "f3a56d806dea84d8441d58f79867ad5eb727b0d5f3fb07fe1300c25358b0e2f0",
        "observation",
        "2016",
        "Health Financing System Assessment Fig 4-2, MOH facility database. Six provincial rows of one each, including Torba mini-hospital.",
        {"VUT": 6},
    ),
    "Barbados MOH / PAHO": (
        "https://www.paho.org/sites/default/files/2025-06/pharmaceutical-country-profile-barbados.pdf",
        "15a68ecdb560d9a996cc83abb8ee7de77bd98ea69275bd7d617843cf93e296b4",
        "publication snapshot",
        "2011-09",
        "Pharmaceutical Country Profile Table 3, hospitals including four geriatric hospitals. Observation year unspecified.",
        {"BRB": 7},
    ),
    "Marshall Islands / World Bank": (
        BANK
        + "559481629137935248/pdf/Environmental-and-Social-Management-Framework-ESMF-RMI-COVID-19-Emergency-Response-Project-P173887.pdf",
        "2857f609d293784ef14f260d4e4893557d595a0f355f65981299224bfbd5b54b",
        "publication snapshot",
        "2020-05-24",
        "RMI ESMF section 5.2.1, named hospitals in Majuro and Ebeye. Excludes quarantine site. Observation year unspecified.",
        {"MHL": 2},
    ),
}
DIGEST = {url: sha for url, sha, *_ in EDITIONS.values()}


ZWE = "Zimbabwe MOHCC DHIS2"
# Table 4. Independent hospital, clinic and all-facility columns.
PROVINCES = {
    "Bulawayo": (5, 56, 61),
    "Harare": (14, 91, 105),
    "Manicaland": (44, 275, 319),
    "Mashonaland East": (24, 208, 232),
    "Mashonaland Central": (15, 127, 142),
    "Mashonaland West": (22, 197, 219),
    "Masvingo": (30, 174, 204),
    "Matabeleland North": (21, 144, 165),
    "Matabeleland South": (19, 124, 143),
    "Midlands": (29, 248, 277),
}
TORBA = ("Torba", "Sanma", "Penama", "Malampa", "Shefa", "Tafea")
ZURL = "https://files.aho.afro.who.int/afahobckpcontainer/production/files/Zimbabwe_Comprehensive_HLMA_Report_2023_2023_v5.pdf"
EDITIONS[ZWE] = (
    ZURL,
    None,
    "observation",
    "2022",
    "MOHCC DHIS2 via WHO AFRO HLMA Table 4, hospital column only. All ten provinces.",
    {"ZWE": 223},
)


def integrate(include, load, put, audit, check):
    from .coverage_world import COUNTRIES

    archive = audit.setdefault("hospital_archive", {})
    for key, (url, sha, basis, period, definition, counts) in EDITIONS.items():
        if not include(key):
            continue

        def validate(path, expected=sha):
            if filehash(path, check) != expected:
                raise ValueError("Unreviewed hospital publication")
            return True

        if key == ZWE:
            from .service_publications import snapshot

            if any(h + c != n for h, c, n in PROVINCES.values()) or tuple(
                map(sum, zip(*PROVINCES.values()))
            ) != (223, 1644, 1867):
                raise ValueError("Zimbabwe table imbalance")
            audit["receipts"][key] = snapshot(url, definition, PROVINCES)
            definition = audit["receipts"][key]["locator"]
            verified = True
        else:
            verified = load(key, url, "health_pdf", validate)
        if key in (ZWE, "World Bank Vanuatu"):
            local = (
                {a: t[0] for a, t in PROVINCES.items()}
                if key == ZWE
                else dict.fromkeys(TORBA, 1)
            )
            (iso,) = counts
            if sum(local.values()) != counts[iso]:
                raise ValueError("Regional discrepancy")
            audit["regional"].extend(
                {
                    "iso": iso,
                    "area": area,
                    "indicator": "hospitals",
                    "year": int(period),
                    "value": n,
                    "source": key,
                }
                for area, n in local.items()
            )
        if not verified:
            audit["receipts"][key] = {
                "url": url,
                "sha256": sha,
                "retrieved": REVIEW,
                "alternative": True,
                "cache": "bundled_snapshot",
                "stale": False,
            }
        audit["receipts"][key]["locator"] = definition
        archive[key] = {
            "period": period,
            "basis": basis,
            "counts": {k: v for k, v in counts.items() if k in COUNTRIES},
        }
        if basis == "observation":
            put("hospitals", key, {(iso, int(period)): n for iso, n in counts.items()})


def matrix(rows, editions):
    """Retain an annual field, plus separately typed publication and registry counts."""
    for iso, row in rows.items():
        result = dict(row)
        if not row["hospitals"] and row["hospitals"] != 0:
            result["missing_reason"] = "No accepted annual total in checked sources"
        else:
            result["missing_reason"] = ""
        result["alternative"] = row["office"] or "No government reference"
        for basis, prefix in (
            ("directory", "directory"),
            ("publication snapshot", "snapshot"),
        ):
            for field in (
                "count",
                "period",
                "publisher",
                "definition",
                "source_url",
                "retrieved",
                "sha256",
                "cache",
            ):
                result[f"{prefix}_{field}"] = ""
            for name, edition in editions.items():
                if edition["basis"] != basis or iso not in edition["counts"]:
                    continue
                info = edition["receipt"]
                if result[prefix + "_publisher"]:
                    raise ValueError("Conflicting archive editions")
                for field, value in {
                    "count": edition["counts"][iso],
                    "period": edition["period"],
                    "publisher": name,
                    "definition": info["locator"],
                    "source_url": info["url"],
                    "retrieved": info["retrieved"],
                    "sha256": info["sha256"],
                    "cache": info["cache"],
                }.items():
                    result[f"{prefix}_{field}"] = value
        result["status"] = (
            (
                "legacy publication snapshot"
                if "publication snapshot" in result["definition"].lower()
                else "annual series"
            )
            if not result["missing_reason"]
            else "publication snapshot only"
            if result["snapshot_publisher"]
            else "directory only"
            if result["directory_publisher"]
            else "missing"
        )
        if not result["missing_reason"] and not all(
            result[k]
            for k in (
                "year",
                "publisher",
                "source_url",
                "definition",
                "sha256",
                "retrieved",
            )
        ):
            raise ValueError(f"Incomplete hospital provenance for {iso}")
        yield result


def breakdowns(rows):
    """Return evidence for independent facets, not a partition or a replacement total."""
    from .coverage_editions import COLUMNS
    from .coverage_editions import EDITIONS as releases
    from .hospital_sources import TABLES
    from .service_publications import JO25

    def emit(iso, period, name, values, url, digest, retrieved, definition):
        for category, n in values.items():
            yield {
                "iso3": iso,
                "year": period,
                "publisher": name,
                "category": category,
                "value": n,
                "definition": definition,
                "source_url": url,
                "sha256": digest,
                "retrieval_date": retrieved,
                "aggregation": "independent facet only",
            }

    for iso, row in rows.items():
        key = row["publisher"]
        groups = {}
        if key == KENYA:
            # FBO is not synonymous with charitable ownership.
            public, private, faith, _total = map(sum, zip(*KENYA_LEVELS))
            groups = {"government": public, "private": private, "faith_based": faith}
        elif key == "Brazil ANS CNES" and int(row["year"]) in TABLES[key][-1]:
            general, special = TABLES[key][-1][int(row["year"])]
            groups = {"general": general, "specialized": special}
        elif key in releases and int(row["year"]) == releases[key][1]:
            stats = releases[key][-1]
            for column, category in (
                ("public_hospitals", "government"),
                ("private_hospitals", "private"),
                ("specialized_hospitals", "specialized"),
                ("general_hospitals", "general"),
            ):
                if column in stats:
                    groups[category] = stats[column]
        elif key == "Jordan DOS 2025":
            stats = dict(zip(COLUMNS, map(sum, zip(*JO25.values()))))
            groups = {
                "private": stats["private_hospitals"],
                "government": stats["other_government_hospitals"]
                + stats["ministry_hospitals"],
            }
        if groups:
            if any(n > int(row["hospitals"]) for n in groups.values()):
                raise ValueError("Category exceeds total")
            yield from emit(
                iso,
                int(row["year"]),
                key,
                groups,
                row["source_url"],
                row["sha256"],
                row["retrieved"],
                row["definition"],
            )
