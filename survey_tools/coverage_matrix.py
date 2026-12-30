"""Long-form observations, including explicit gaps and source scope."""

import csv
import re

from .hospital_updates import NATIONAL, PDF
from .infrastructure_data import ACCESS
from .coverage_editions import EDITIONS
from .facility_indicators import FIELDS
from .coverage_expansion import METRICS
from .psa_facilities import CAPACITY, EDU
from .singapore_schools import METRICS as SG_METRICS, MOE, REGIONAL

# English ISO 3166-1 short names (iso-codes). Identifiers define scope.
NAMES = {
    "AFG": "Afghanistan",
    "AGO": "Angola",
    "ALB": "Albania",
    "AND": "Andorra",
    "ARE": "United Arab Emirates",
    "ARG": "Argentina",
    "ARM": "Armenia",
    "ATG": "Antigua and Barbuda",
    "AUS": "Australia",
    "AUT": "Austria",
    "AZE": "Azerbaijan",
    "BDI": "Burundi",
    "BEL": "Belgium",
    "BEN": "Benin",
    "BFA": "Burkina Faso",
    "BGD": "Bangladesh",
    "BGR": "Bulgaria",
    "BHR": "Bahrain",
    "BHS": "Bahamas",
    "BIH": "Bosnia and Herzegovina",
    "BLR": "Belarus",
    "BLZ": "Belize",
    "BOL": "Bolivia, Plurinational State of",
    "BRA": "Brazil",
    "BRB": "Barbados",
    "BRN": "Brunei Darussalam",
    "BTN": "Bhutan",
    "BWA": "Botswana",
    "CAF": "Central African Republic",
    "CAN": "Canada",
    "CHE": "Switzerland",
    "CHL": "Chile",
    "CHN": "China",
    "CIV": "Côte d'Ivoire",
    "CMR": "Cameroon",
    "COD": "Congo, The Democratic Republic of the",
    "COG": "Congo",
    "COL": "Colombia",
    "COM": "Comoros",
    "CPV": "Cabo Verde",
    "CRI": "Costa Rica",
    "CUB": "Cuba",
    "CYP": "Cyprus",
    "CZE": "Czechia",
    "DEU": "Germany",
    "DJI": "Djibouti",
    "DMA": "Dominica",
    "DNK": "Denmark",
    "DOM": "Dominican Republic",
    "DZA": "Algeria",
    "ECU": "Ecuador",
    "EGY": "Egypt",
    "ERI": "Eritrea",
    "ESP": "Spain",
    "EST": "Estonia",
    "ETH": "Ethiopia",
    "FIN": "Finland",
    "FJI": "Fiji",
    "FRA": "France",
    "FSM": "Micronesia, Federated States of",
    "GAB": "Gabon",
    "GBR": "United Kingdom",
    "GEO": "Georgia",
    "GHA": "Ghana",
    "GIN": "Guinea",
    "GMB": "Gambia",
    "GNB": "Guinea-Bissau",
    "GNQ": "Equatorial Guinea",
    "GRC": "Greece",
    "GRD": "Grenada",
    "GTM": "Guatemala",
    "GUY": "Guyana",
    "HND": "Honduras",
    "HRV": "Croatia",
    "HTI": "Haiti",
    "HUN": "Hungary",
    "IDN": "Indonesia",
    "IND": "India",
    "IRL": "Ireland",
    "IRN": "Iran, Islamic Republic of",
    "IRQ": "Iraq",
    "ISL": "Iceland",
    "ISR": "Israel",
    "ITA": "Italy",
    "JAM": "Jamaica",
    "JOR": "Jordan",
    "JPN": "Japan",
    "KAZ": "Kazakhstan",
    "KEN": "Kenya",
    "KGZ": "Kyrgyzstan",
    "KHM": "Cambodia",
    "KIR": "Kiribati",
    "KNA": "Saint Kitts and Nevis",
    "KOR": "Korea, Republic of",
    "KWT": "Kuwait",
    "LAO": "Lao People's Democratic Republic",
    "LBN": "Lebanon",
    "LBR": "Liberia",
    "LBY": "Libya",
    "LCA": "Saint Lucia",
    "LIE": "Liechtenstein",
    "LKA": "Sri Lanka",
    "LSO": "Lesotho",
    "LTU": "Lithuania",
    "LUX": "Luxembourg",
    "LVA": "Latvia",
    "MAR": "Morocco",
    "MCO": "Monaco",
    "MDA": "Moldova, Republic of",
    "MDG": "Madagascar",
    "MDV": "Maldives",
    "MEX": "Mexico",
    "MHL": "Marshall Islands",
    "MKD": "North Macedonia",
    "MLI": "Mali",
    "MLT": "Malta",
    "MMR": "Myanmar",
    "MNE": "Montenegro",
    "MNG": "Mongolia",
    "MOZ": "Mozambique",
    "MRT": "Mauritania",
    "MUS": "Mauritius",
    "MWI": "Malawi",
    "MYS": "Malaysia",
    "NAM": "Namibia",
    "NER": "Niger",
    "NGA": "Nigeria",
    "NIC": "Nicaragua",
    "NLD": "Netherlands",
    "NOR": "Norway",
    "NPL": "Nepal",
    "NRU": "Nauru",
    "NZL": "New Zealand",
    "OMN": "Oman",
    "PAK": "Pakistan",
    "PAN": "Panama",
    "PER": "Peru",
    "PHL": "Philippines",
    "PLW": "Palau",
    "PNG": "Papua New Guinea",
    "POL": "Poland",
    "PRK": "Korea, Democratic People's Republic of",
    "PRT": "Portugal",
    "PRY": "Paraguay",
    "PSE": "Palestine, State of",
    "QAT": "Qatar",
    "ROU": "Romania",
    "RUS": "Russian Federation",
    "RWA": "Rwanda",
    "SAU": "Saudi Arabia",
    "SDN": "Sudan",
    "SEN": "Senegal",
    "SGP": "Singapore",
    "SLB": "Solomon Islands",
    "SLE": "Sierra Leone",
    "SLV": "El Salvador",
    "SMR": "San Marino",
    "SOM": "Somalia",
    "SRB": "Serbia",
    "SSD": "South Sudan",
    "STP": "Sao Tome and Principe",
    "SUR": "Suriname",
    "SVK": "Slovakia",
    "SVN": "Slovenia",
    "SWE": "Sweden",
    "SWZ": "Eswatini",
    "SYC": "Seychelles",
    "SYR": "Syrian Arab Republic",
    "TCD": "Chad",
    "TGO": "Togo",
    "THA": "Thailand",
    "TJK": "Tajikistan",
    "TKM": "Turkmenistan",
    "TLS": "Timor-Leste",
    "TON": "Tonga",
    "TTO": "Trinidad and Tobago",
    "TUN": "Tunisia",
    "TUR": "Türkiye",
    "TUV": "Tuvalu",
    "TZA": "Tanzania, United Republic of",
    "UGA": "Uganda",
    "UKR": "Ukraine",
    "URY": "Uruguay",
    "USA": "United States",
    "UZB": "Uzbekistan",
    "VAT": "Holy See (Vatican City State)",
    "VCT": "Saint Vincent and the Grenadines",
    "VEN": "Venezuela, Bolivarian Republic of",
    "VNM": "Viet Nam",
    "VUT": "Vanuatu",
    "WSM": "Samoa",
    "YEM": "Yemen",
    "ZAF": "South Africa",
    "ZMB": "Zambia",
    "ZWE": "Zimbabwe",
}

EXTRA = [
    "institutional_deliveries_pct",
    "private_clinics",
    "inpatient_beds_used",
    "inpatient_facilities",
    "available_public_beds",
    "available_private_beds",
    "ministry_hospitals",
    "other_government_hospitals",
    "general_hospitals",
    "public_hospitals",
    "private_hospitals",
    "university_hospitals",
    "specialized_hospitals",
    "acute_hospitals",
    "psychiatric_hospitals",
    "community_hospitals",
    "hospital_beds",
    "available_hospital_beds",
    "public_beds",
    "beds_all_settings",
    "icu_beds",
    "clinics_and_health_centers",
    "government_health_clinics",
    "community_health_centers",
    "rural_health_centers",
    "private_pharmacies",
    "pharmacies",
    "nurses",
    "midwives",
    "emergency_departments",
    "medical_laboratories",
    "clinics",
    "ambulance_stations",
    "un_population_2023",
]
MAPPED = (
    "osm_features",
    "osm_amenity_hospital",
    "osm_amenity_clinic",
    "osm_amenity_pharmacy",
    "osm_healthcare_laboratory",
    "osm_emergency_ambulance_station",
)
EDUCATION_MAP = ("osm_education_features", "osm_amenity_school", "osm_amenity_college",
                 "osm_amenity_university", "osm_amenity_kindergarten")
PUBLISHERS = {
    "SP.POP.TOTL": "World Bank",
    "WPP2024": "UN DESA",
    "UIS": "UNESCO UIS",
    "UIS archive": "UNESCO UIS",
    "WHS6_102": "WHO GHO",
    "HWF_0002": "WHO GHO",
    "HWF_0007": "WHO GHO",
    "CMS records": "US CMS",
    "MY MOH": "Malaysia MOH",
}
UNITS = {
    **{metric:"percent" for metric in ACCESS.values()},
    "hospitals_per_100000":"per 100000 people",
    **{m:"percent" for m in FIELDS.values() if m.endswith("_pct")},
    "institutional_deliveries_pct": "% of deliveries",
    "population": "people",
    "population_estimate": "people",
    "un_population_2023": "people",
    "beds_per_10000": "beds per 10000 people",
    "primary_ger_pct": "gross enrolment %",
    "medicare_ids_release_year": "registered IDs",
}
LEVEL = {
    "Tanzania NBS PHC": "region",
    "Burundi INSBU": "health province",
    "Zimbabwe MOHCC DHIS2": "province",
    "World Bank Vanuatu": "province",
    "OurAirports":"municipality", "Brunei MOE":"district", "Hong Kong EDB":"region",
    REGIONAL: "planning region", "PSA beds": "region",
    "PSA hospitals": "region", "PSA schools": "region",
    "Malaysia MOE": "district",
    "DBE ZA": "province",
    "HDX inventory ETH": "region",
    "eHealth Africa via HDX": "local government area",
    "Jordan DOS": "governorate",
    "Jordan DOS 2025": "governorate",
    "France education": "region",
    "Qatar municipalities": "municipality",
    "Eurostat": "NUTS2",
    "GASTAT": "region",
    "Kemenkes": "province",
    "CAPMAS hospitals": "governorate",
    "CMS records": "state/territory",
    "IBGE 6579": "federation unit",
    "MY MOH": "state/territory",
    "Geoscience Australia": "state/territory",
    "RBI Table 24": "state/UT",
}


def candidates(items):
    """Catalogue metadata only. A group association is not evidence of completeness."""
    result = {}
    for item in items:
        slug = item.get("name", "")
        if not re.fullmatch("[a-z0-9_-]{2,120}", slug) or slug.startswith("hotosm_"):
            continue
        for group in item.get("groups") or []:
            iso = group.get("name", "").upper()
            if iso in NAMES:
                result.setdefault(iso, []).append(
                    "https://data.humdata.org/dataset/" + slug
                )
    return {iso: sorted(set(links)) for iso, links in result.items()}


def scope(key, region):
    if not key:
        return "unknown"
    if key.startswith("HOT "):
        return "observed mapped facilities"
    if key == "eHealth Africa via HDX":
        return "non-government facility inventory"
    if key in ("CMS records", "Geoscience Australia"):
        return "government registry"
    from .hospital_national import RECORDS
    if key in RECORDS and RECORDS[key][3].startswith("OFFICIAL_"):
        return "official national statistics"
    if key=="World Bank Vanuatu":
        return "international compilation"
    if key in ("Zimbabwe MOHCC DHIS2", "Kenya Master Facility List") and not region:
        return "official national statistics"
    if region:
        return (
            "administrative estimate"
            if key == "IBGE 6579"
            else "official administrative statistics"
        )
    if key in ("WPP2024", "SP.POP.TOTL"):
        return "international estimate"
    from .hospital_sources import TABLES as hospital_tables, WORLD_BANK
    if key in hospital_tables and key != WORLD_BANK:
        return "official national statistics"
    if key in ("Palestine PCBS", "Rwanda MOH",MOE, "PSA beds", "PSA hospitals", "PSA schools") or key in NATIONAL or key in EDITIONS or key in ("CAPMAS hospitals", "Singapore MOH", "Jordan DOS 2025"):
        return "official national statistics"
    return "international compilation"


def observation(audit, row, metric, key, value, year, area="", flag=""):
    iso = row["iso"]
    receipt = audit["receipts"].get(key, {})
    known = value is not None
    evidence = receipt.get("locator", key)
    if metric in FIELDS.values() and row.get(metric+"_note"):
        evidence += " | " + row[metric+"_note"]
    status = "source validated" if known else "missing"
    if metric.endswith("_unreconciled"):
        status = "review: published total differs"
    if flag:
        status += " | ESTAT flag " + flag
    if metric.startswith("osm_"):
        status = "mapped only" if known else "tag not reported or summary not retrieved"
    if receipt.get("alternative"):
        status += " | " + receipt.get("cache", "alternative")
    if receipt.get("stale"):
        status += " | stale cache"
    if metric == "medicare_ids_release_year":
        status = "release year only"
    alternatives = [
        row.get("office_reference") or row.get("alternative_reference"),
        row.get("osm_extract"),
    ]
    return {
        "iso3": iso,
        "country": NAMES[iso],
        "administrative_level": LEVEL[key] if area else "national",
        "area": area,
        "area_name": audit.get("nuts", {}).get(area, {}).get("name", area)
        if key == "Eurostat"
        else area,
        "indicator": metric,
        "value": value,
        "unit": UNITS.get(metric, "count"),
        "observation_year": None
        if metric.startswith("osm_") or metric == "medicare_ids_release_year"
        else year,
        "publication_year": receipt.get("publication_year"),
        "revision_date": receipt.get("revision_date"),
        "publication_date": audit["national"]["medicare"]["released"]
        if key == "CMS records"
        else "",
        "snapshot_date": row.get("osm_date")
        if key.startswith("HOT ")
        else "2020-10-06"
        if iso == "NGA" and area
        else "",
        "source_url": receipt.get("url"),
        "publisher": PUBLISHERS.get(key, key),
        "license": row.get("osm_license")
        if metric.startswith("osm_")
        else {"UNICEF": "CC BY 3.0 IGO", "eHealth Africa via HDX": "CC BY"}.get(
            key, "check publisher terms"
        ),
        "retrieval_date": receipt.get("retrieved"),
        "source_category": scope(key, area),
        "validation_status": status,
        "confidence_evidence": evidence,
        "sha256": receipt.get("sha256"),
        "missing_reason": "" if known else "no accepted observation in checked sources",
        "alternative_leads": " | ".join(filter(None, alternatives)),
    }


def observations(audit):
    countries = {r["iso"]: r for r in audit["countries"]}
    for row in countries.values():
        for metric in (*METRICS, *EXTRA, *FIELDS.values(), *((*EDU, *CAPACITY) if row["iso"] == "PHL" else SG_METRICS if row["iso"]=="SGP" else ())):
            key = row.get(metric + "_source", "")
            code = (
                next(
                    (
                        c
                        for c in audit.get("nuts", {})
                        if len(c) == 2 and audit["nuts"][c]["iso"] == row["iso"]
                    ),
                    "",
                )
                if key == "Eurostat"
                else ""
            )
            yield observation(
                audit,
                row,
                metric,
                key,
                row.get(metric),
                row.get(metric + "_year"),
                flag=audit.get("nuts", {}).get(code, {}).get("flag", ""),
            )
        for metric in MAPPED:
            yield observation(
                audit, row, metric, "HOT " + row["iso"], row.get(metric), None
            )
        if "osm_education_date" in row:
            for key in EDUCATION_MAP:
                record = observation(audit, row, key, "Education HOT " + row["iso"], row.get(key), None)
                record.update(source_category="observed mapped facilities",
                              snapshot_date=row["osm_education_date"], license="ODbL",
                              alternative_leads=row.get("education_report", ""))
                yield record
    yield from facility_observations(audit, countries)
    from .service_inventory import service_observations
    yield from service_observations(audit,countries)
    for r in audit["regional"]:
        flag = (
            audit.get("nuts", {}).get(r["area"], {}).get("flag", "")
            if r["source"] == "Eurostat"
            else ""
        )
        yield observation(
            audit,
            countries[r["iso"]],
            r["indicator"],
            r["source"],
            r["value"],
            r["year"],
            r["area"],
            flag,
        )


def facility_observations(audit, countries=None):
    if countries is None:
        countries = {r["iso"]: r for r in audit["countries"]}
    for iso, source, key, value, year, area, level in audit.get("facility_counts", []):
        row = observation(audit, countries[iso], key, source, value, year, area)
        if area:
            row["administrative_level"] = level
        if source.startswith("HDX inventory "):
            row["publisher"] = "Ethiopia MoH via 3iS / HDX" if iso == "ETH" else "Giga via HDX"
            row["source_category"] = "facility inventory"
            row["validation_status"] += " | records only"
            row["license"] = audit["receipts"][source]["license"]
        else:
            row["source_category"] = ("official administrative statistics" if area
                                      else "official national statistics")
            if source == "Malaysia MOE":
                row["license"] = "CC BY 4.0"
        yield row


def gaps(audit):
    for row in audit["countries"]:
        iso = row["iso"]
        sources = ["OECD", "WHO Europe HFA_471"]
        if iso == "PHL":
            sources.append("PSA hospitals")
        if iso == "EGY":
            sources.append("CAPMAS hospitals")
        sources.extend(
            k
            for k, (country, _, _, _, _, stats) in EDITIONS.items()
            if country == iso and "hospitals" in stats
        )
        sources.extend(k for k, spec in PDF.items() if iso in spec[-1])
        if iso in ("BHR", "QAT"):
            sources.append("Bahrain NHRA" if iso=="BHR" else "Qatar Open Data")
        scanned = audit["hospital_matches"]
        yield {
            "iso3": iso,
            "country": NAMES[iso],
            "hospitals": row.get("hospitals"),
            "year": row.get("hospitals_year"),
            "chosen": row.get("hospitals_source"),
            "checked": " | ".join(
                k
                + "="
                + (
                    "unavailable"
                    if k not in audit["receipts"]
                    else "matched"
                    if iso in scanned.get(k, [])
                    else "no accepted row"
                )
                for k in sources
            ),
            "other_gaps": row["missing"],
            "office": row.get("office_reference"),
            "context": row.get("alternative_reference"),
            "mapped_only": row.get("osm_extract"),
            "hdx_review_only": " | ".join(audit.get("hdx_candidates", {}).get(iso, [])),
        }


def write_matrix(stage, audit):
    for name, records in (("matrix", observations), ("gaps", gaps)):
        with (stage / (name + ".csv")).open(
            "w", encoding="utf-8-sig", newline=""
        ) as stream:
            for i, row in enumerate(records(audit)):
                if not i:
                    writer = csv.DictWriter(stream, list(row), lineterminator="\n")
                    writer.writeheader()
                writer.writerow(row)
