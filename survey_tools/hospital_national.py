"""Country-specific reviewed evidence. Discovery output must never enter this catalogue automatically."""

from datetime import date

URLS = {
    "MYS": "https://www.moh.gov.my/images/04-penerbitan/health-facts/Health_Facts_2024_updt_23012025.pdf",
    "BLZ": "https://mof.gov.bz/wp-content/uploads/2023/09/belize-offering-memorandum-final.pdf#page=41",
    "TZA": "https://www.nbs.go.tz/uploads/statistics/documents/sw-1720088450-2022%20PHC%20Initial%20Results%20-%20English.pdf",
    "BDI": "https://www.insbu.bi/documents/Annuaires/Annuaire_Statistique_Burundi_Edition_2023.pdf",
    "GNQ": "https://mpde.gq/wp-content/uploads/2024/05/1.5-Camino-Recorrido-2008-2017.pdf",
    "STP": "https://minsaude.st/wp-content/uploads/2023/08/Anuario-de-SAUDE-STP-2022.pdf",
    "ERI": "https://documents.un.org/doc/undoc/gen/g24/030/88/pdf/g2403088.pdf",
    "FSM": "https://documents1.worldbank.org/curated/en/459201506345399463/pdf/107082-REVISED-FSM-PER-FINAL-19-11-17.pdf",
    "SOM": "https://nec.gov.so/wp-content/uploads/2023/04/GROWTH-AND-ECONOMIC-TRANSFORMATION-STRATEGY-GETS-FOR-SOMALIA-SOCIAL-SECTOR-EDUCATION-AND-HEALTH-FOR-WOMEN-AND-YOUTH-EMPOWERMENT.pdf",
    "YEM": "https://documents1.worldbank.org/curated/en/099112524175015864/pdf/BOSIB148e2ea8002719dfa10a07a55e303c.pdf",
    "SYR": "https://applications.emro.who.int/docs/9789292742003-eng.pdf",
    "ZMB": "https://www.moh.gov.zm/wp-admin/admin-ajax.php?action=wpfd&juwpfisadmin=false&task=file.download&wpfd_category_id=51&wpfd_file_id=7149",
}
# Digests of retrieved PDFs where available. Kept separate from transcription hashes.
DOCUMENTS = {
    "MYS": "a008a7432c8d9210ebe5554c43b50f9a0ef224fbfdab11b4cab4589195dc2bcf",
    "TZA": "770a460d295b8377cc7f21c3e3ce906df5303554749ceb2c448da24bcce355d2",
    "BDI": "60ab9924872a6da36833222d40f1c20ab237221e37747bd0d5bb0ffd1b1cdbda",
    "STP": "75f216115da10be0a122e58cf222ee8386140c29111361bfcb54bbd1079b5119",
    "ERI": "91f8aa4aab4a5741e64cbcd8233bc09356128aacb3eda68dea551b44dfba00e5",
    "SOM": "677add4e39be2de33401472b8d1304646a654111b1ad93b0a8619f36cbedd52f",
    "FSM": "98e3a68d164d9beb5f2e6452705a37244e1a0706e39df0f70b4c9c30a6dc285c",
    "YEM": "67667e1149c9302f76594a82a5274711846daa041a579fcf14ef3977a2f1ecf4",
}
# Source, country, reference year, published count, type, definition.
RECORDS = {
    "Malaysia Ministry of Health": (
        "MYS", 2023, 362, "OFFICIAL_DERIVED",
        "Health Facts 2024 PDF p.2 section 5, 2023 Hospital rows, Number column. "
        "MOH 138, non-MOH Army 5 and University 7, licensed private 212. "
        "Excludes separate Special Medical Institution class (11, including hospital-named sites), "
        "maternity homes, nursing homes and hospices. Not a count of all inpatient sites.",
    ),
    "Belize Ministry of Finance": (
        "BLZ", 2010, 15, "OFFICIAL_DERIVED",
        "Historical only. Offering memorandum p. 41 indexed Ministry text, 31 December 2010. "
        "Seven public (one referral, three regional, three district) plus eight private hospitals. "
        "Approximate beds excluded. Direct PDF returned 404. Transcription hash only.",
    ),
    "Tanzania NBS PHC": (
        "TZA",
        2022,
        676,
        "OFFICIAL_NATIONAL",
        "2022 PHC Table 6 hospital column across 31 regions, mainland 662 plus Zanzibar 14. Community census, excludes dispensaries and health centres.",
    ),
    "Burundi INSBU": (
        "BDI",
        2020,
        149,
        "OFFICIAL_NATIONAL",
        "INSBU 2023 Tables 4.03 and 4.04, last reconciled aggregate across 18 health provinces. Ownership splits disagree. Later totals quarantined.",
    ),
    "Equatorial Guinea MPDE": (
        "GNQ",
        2017,
        18,
        "OFFICIAL_NATIONAL",
        "Camino Recorrido PDF p.98, Ministry and INEGE 2017. 2 regional, 5 provincial, 11 district. Other nonhospital facilities do not reconcile, excluded.",
    ),
    "São Tomé and Príncipe MOH": (
        "STP",
        2022,
        2,
        "OFFICIAL_NATIONAL",
        "Ministry yearbook Table 13, operational hospitals 2015–2022. One referral and one regional. Health centres and posts excluded.",
    ),
    "Eritrea national report to UN": (
        "ERI",
        2023,
        30,
        "OFFICIAL_NATIONAL",
        "Para 16, December infrastructure. 30 hospitals + 54 health centres + 263 stations/clinics = 347 facilities.",
    ),
    "Somalia National Economic Council": (
        "SOM",
        2020,
        61,
        "OFFICIAL_NATIONAL",
        "GETS social sector PDF p.58, March 2020. 11 public + 50 private. National scope as reported.",
    ),
    "World Bank FSM PER": (
        "FSM",
        2011,
        5,
        "INTERNATIONAL_COMPILATION",
        "PER para 156, national hospital count in 2011. Do not use the 2013 public-only table or 2014 narrative as the year.",
    ),
    "WHO EMRO Syria CCS": (
        "SYR",
        2019,
        520,
        "INTERNATIONAL_COMPILATION",
        "WHO CCS PDF p.19. All hospitals, 129 public across four ministries, remainder private. Reference year as reported, not today's capacity.",
    ),
    "World Bank Yemen project": (
        "YEM",
        2024,
        277,
        "INTERNATIONAL_COMPILATION",
        "Project update PDF p.16, November 2024 hospital denominator for Yemen. 140 supported, excludes PHCs. Project universe, ownership coverage unspecified.",
    ),
    "Zambia Ministry of Health NHSP": (
        "ZMB",
        2021,
        212,
        "OFFICIAL_DERIVED",
        "NHSP revised Feb 2023 PDF p.30. December 2021, levels 4/3/2/1 plus mini hospitals (7+7+36+100+62). Excludes centres and posts. Standard levels alone 150.",
    ),
}


def reconcile(expected, rows, *, iso, year, definition, partition, reported=None):
    """Require an independently supplied complete, non-overlapping partition."""
    codes = set(expected)
    if (
        not codes
        or len(codes) != len(expected)
        or not all(codes)
        or not partition
        or not definition
        or not iso
        or type(year) != int
        or not 1900 <= year <= date.today().year
    ):
        raise ValueError("Unverified administrative partition")
    seen = set()
    total = 0
    for row in rows:
        code = row["code"]
        if (
            code not in codes
            or code in seen
            or (row["iso3"], row["year"], row["definition"], row["partition"])
            != (iso, year, definition, partition)
        ):
            raise ValueError("Duplicate, foreign or incompatible region")
        n = row["value"]
        if type(n) != int or n < 0:
            raise ValueError("Missing or invalid hospital count")
        total += n
        seen.add(code)
    if seen != codes or (
        reported is not None and (type(reported) != int or total != reported)
    ):
        raise ValueError("Incomplete or conflicting regional total")
    return total


TZA_ROWS = {
    "Dodoma": 26,
    "Arusha": 43,
    "Kilimanjaro": 33,
    "Tanga": 22,
    "Morogoro": 44,
    "Pwani": 22,
    "Dar es Salaam": 76,
    "Lindi": 16,
    "Mtwara": 17,
    "Ruvuma": 25,
    "Iringa": 19,
    "Mbeya": 34,
    "Singida": 23,
    "Tabora": 24,
    "Rukwa": 11,
    "Kigoma": 20,
    "Shinyanga": 15,
    "Kagera": 21,
    "Mwanza": 41,
    "Mara": 33,
    "Manyara": 16,
    "Njombe": 22,
    "Katavi": 9,
    "Simiyu": 18,
    "Geita": 20,
    "Songwe": 12,
    "Kaskazini Unguja": 1,
    "Kusini Unguja": 1,
    "Mjini Magharibi": 7,
    "Kaskazini Pemba": 2,
    "Kusini Pemba": 3,
}
BDI_AREAS = (
    "Bubanza",
    "Bujumbura",
    "Bururi",
    "Cankuzo",
    "Cibitoke",
    "Gitega",
    "Karusi",
    "Kayanza",
    "Kirundo",
    "Makamba",
    "Muramvya",
    "Mwaro",
    "Muyinga",
    "Bujumbura-Mairie",
    "Ngozi",
    "Rumonge",
    "Rutana",
    "Ruyigi",
)
BDI_ROWS = {
    "Bubanza": (5, 5, 8, 8),
    "Bujumbura": (8, 10, 15, 16),
    "Bururi": (6, 6, 8, 10),
    "Cankuzo": (2, 2, 4, 4),
    "Cibitoke": (8, 10, 14, 9),
    "Gitega": (15, 22, 23, 24),
    "Karusi": (3, 3, 7, 8),
    "Kayanza": (4, 4, 7, 8),
    "Kirundo": (3, 3, 11, 8),
    "Makamba": (9, 9, 14, 13),
    "Muramvya": (4, 4, 6, 7),
    "Mwaro": (6, 6, 9, 7),
    "Muyinga": (7, 7, 7, 9),
    "Bujumbura-Mairie": (39, 49, 52, 47),
    "Ngozi": (10, 12, 13, 16),
    "Rumonge": (7, 10, 13, 10),
    "Rutana": (5, 5, 7, 6),
    "Ruyigi": (8, 8, 9, 10),
}


def provinces(year):
    if year not in range(2020, 2024):
        raise ValueError("No reviewed table")
    return [
        {
            "code": name,
            "iso3": "BDI",
            "year": year,
            "definition": "Hôpitaux",
            "partition": "INSBU-4.04",
            "value": series[year - 2020],
        }
        for name, series in BDI_ROWS.items()
    ]


def integrate(include, put, audit, check):
    from .service_publications import snapshot

    for key, (iso, year, n, kind, definition) in RECORDS.items():
        if not include(key):
            continue
        check()
        if iso == "MYS" and n != 138 + 5 + 7 + 212:
            raise ValueError("Malaysian hospital rows disagree")
        if iso == "BLZ" and n != 1 + 3 + 3 + 8:
            raise ValueError("Belize hospital sectors disagree")
        if iso == "ZMB" and (
            n != sum((7, 7, 36, 100, 62))
            or n + 1720 + 1388 != 3320
            or 2834 + 385 + 101 != 3320
        ):
            raise ValueError("Facility levels do not reconcile")
        if (iso == "SOM" and n != 11 + 50) or (iso == "ERI" and n + 54 + 263 != 347):
            raise ValueError("Hospital total mismatch")
        values = {(iso, year): n}
        if iso == "GNQ" and n != 2 + 5 + 11:
            raise ValueError("Hospital tiers disagree")
        if iso == "STP":
            values.update({(iso, y): 2 for y in range(2015, 2022)})
        if iso == "BDI":
            parts = provinces(year)
            reconcile(
                BDI_AREAS,
                parts,
                iso=iso,
                year=year,
                definition="Hôpitaux",
                partition="INSBU-4.04",
                reported=n,
            )
            audit["regional"].extend(
                {
                    "iso": iso,
                    "area": p["code"],
                    "indicator": "hospitals",
                    "year": year,
                    "value": p["value"],
                    "source": key,
                }
                for p in parts
            )
        if iso == "TZA":
            islands = {
                "Kaskazini Unguja",
                "Kusini Unguja",
                "Mjini Magharibi",
                "Kaskazini Pemba",
                "Kusini Pemba",
            }
            if (
                len(TZA_ROWS) != 31
                or sum(v for a, v in TZA_ROWS.items() if a not in islands) != 662
                or sum(TZA_ROWS[a] for a in islands) != 14
                or sum(TZA_ROWS.values()) != n
            ):
                raise ValueError("Tanzanian census mismatch")
            audit["regional"].extend(
                {
                    "iso": iso,
                    "area": area,
                    "indicator": "hospitals",
                    "year": year,
                    "value": v,
                    "source": key,
                }
                for area, v in TZA_ROWS.items()
            )
        receipt = snapshot(
            URLS[iso],
            kind + " | " + definition,
            [
                RECORDS[key],
                sorted(values.items()),
                BDI_ROWS if iso == "BDI" else TZA_ROWS if iso == "TZA" else None,
            ],
        )
        receipt["retrieved"] = "2026-12-30"
        if iso in DOCUMENTS:
            receipt["document_sha256"] = DOCUMENTS[iso]
        audit["receipts"][key] = receipt
        put("hospitals", key, values)
