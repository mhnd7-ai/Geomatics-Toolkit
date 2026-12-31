"""Country-specific reviewed evidence. Discovery output must never enter this catalogue automatically."""

import json
from datetime import date
from pathlib import Path

# Load national records from configurable file (packaged in survey_tools/config/)
NATIONAL_RECORDS_PATH = Path(__file__).parent / "config/national_records.json"
with NATIONAL_RECORDS_PATH.open(encoding="utf8") as f:
    NATIONAL_RECORDS = json.load(f)

URLS = NATIONAL_RECORDS["urls"]
DOCUMENTS = NATIONAL_RECORDS["document_sha256"]

# Convert records to the expected tuple format for backward compatibility
RECORDS = {}
for publisher, data in NATIONAL_RECORDS["records"].items():
    RECORDS[publisher] = (
        data["iso3"],
        data["year"],
        data["hospitals"],
        data["classification"],
        data["definition"],
    )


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
