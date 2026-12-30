"""Fixed public queries. Registry records are kept separate from national statistics."""

import json
import re
from collections import Counter, defaultdict
from urllib.parse import quote

from .service_codes import CODES

QIDS = {q: k for k, (_, q) in CODES.items()}
ISO2 = {a: k for k, (a, _) in CODES.items()}
QUERIES = {
    "wd_hospitals": "?item wdt:P31 wd:Q16917",
    "wd_schools": "?item wdt:P31 wd:Q3914",
    "wd_museums": "?item wdt:P31 wd:Q33506",
    "wd_archaeological_sites": "?item wdt:P31 wd:Q839954",
    "wd_universities": "VALUES ?type { wd:Q3918 wd:Q875538 wd:Q902104 } ?item wdt:P31 ?type",
    "wd_public_universities": "?item wdt:P31 wd:Q875538",
    "wd_private_universities": "?item wdt:P31 wd:Q902104",
    "wd_conflicting_universities": "?item wdt:P31 wd:Q875538, wd:Q902104",
}
CIVIC = {
    "wd_libraries": "Q7075",
    "wd_cultural_centers": "Q1329623",
    "wd_sports_venues": "Q1076486",
    "wd_stadiums": "Q483110",
    "wd_ports": "Q44782",
    "wd_railway_stations": "Q55488",
    "wd_banks": "Q22687",
    "wd_post_offices": "Q35054",
    "wd_fire_stations": "Q1195942",
    "wd_police_stations": "Q861951",
    "wd_colleges": "Q189004",
    "wd_research_universities": "Q15936437",
    "wd_art_museums": "Q207694",
}
INFRASTRUCTURE = {
    "wd_mosques": "Q32815",
    "wd_church_buildings": "Q16970",
    "wd_hotels": "Q27686",
    "wd_restaurants": "Q11707",
    "wd_factories": "Q83405",
    "wd_industrial_parks": "Q1662100",
    "wd_power_stations": "Q159719",
    "wd_water_towers": "Q274153",
    "wd_wastewater_plants": "Q15242449",
    "wd_roads": "Q34442",
    "wd_bus_stations": "Q494829",
    "wd_bus_stops": "Q953806",
    "wd_tram_stops": "Q2175765",
    "wd_bridges": "Q12280",
}
CIVIC.update(INFRASTRUCTURE)
QUERIES.update({k: "?item wdt:P31 wd:" + q for k, q in CIVIC.items()})
WD = {
    k: "https://query.wikidata.org/sparql?format=json&query="
    + quote(
        "SELECT ?country (COUNT(DISTINCT ?item) AS ?count) WHERE { "
        + clause
        + " ; wdt:P17 ?country . } GROUP BY ?country"
    )
    for k, clause in QUERIES.items()
}
WHC = "https://data.unesco.org/api/explore/v2.1/catalog/datasets/whc001/exports/json"
FRANCE = "https://data.education.gouv.fr/api/explore/v2.1/catalog/datasets/fr-en-annuaire-education/exports/json?select=identifiant_de_l_etablissement%2Ctype_etablissement%2Cstatut_public_prive%2Ccode_departement%2Ccode_region"
UGC = "https://www.ugc.gov.in/"
ASI = "https://www.pib.gov.in/PressReleasePage.aspx?PRID=2225408&lang=1&reg=1"
BHR = {
    "universities-and-training-institutes": ("university", {"UNIVERSITIES"}),
    "museums": ("museum", {"MUSEUMS", "PERSONAL MUSEUMS"}),
    "hospitals": ("hospital", {"HOSPITALS"}),
    "public-schools": ("school", {"PUBLIC SCHOOLS - GIRLS", "PUBLIC SCHOOLS - BOYS"}),
    "private-schools": ("school", {"PRIVATE SCHOOLS"}),
}
BH = "https://www.data.gov.bh/api/explore/v2.1/catalog/datasets/geographical-locations-of-"
QA = "https://www.data.gov.qa/api/explore/v2.1/catalog/datasets/"
SCHOOL = "number-of-public-schools-their-classes-students-and-teachers-by-level-of-education-and-type-of"
MUNICIPAL = "number-of-public-schools-and-their-students-by-municipality-level-of-education-and-type-of-school"


def wikidata(path, metric):
    doc = json.loads(path.read_bytes())
    if doc["head"]["vars"] != ["country", "count"]:
        raise ValueError("Unexpected aggregate fields")
    result = {}
    for row in doc["results"]["bindings"]:
        entity = row["country"]["value"].removeprefix("http://www.wikidata.org/entity/")
        iso = QIDS.get(entity)
        if not iso:
            continue
        value = row["count"]["value"]
        if not re.fullmatch("[1-9][0-9]{0,8}", value) or iso in result:
            raise ValueError("Invalid inventory")
        result[iso] = int(value)
    if metric != "wd_conflicting_universities" and len(result) < (
        10 if metric in CIVIC else 100
    ):
        raise ValueError("Partial global inventory")
    return result


def heritage(path):
    seen = set()
    countries = defaultdict(Counter)
    unassigned = []
    for row in json.loads(path.read_bytes()):
        uid = row["id_no"]
        if uid in seen or row["category"] not in {"Natural", "Mixed", "Cultural"}:
            raise ValueError("Duplicate or invalid property")
        seen.add(uid)
        codes = row["iso_codes"] or []
        if not codes:
            unassigned.append(uid)
        for code in set(codes):
            if code in ISO2:
                countries[ISO2[code]][row["category"]] += 1
    if len(seen) < 1200 or len(countries) < 150:
        raise ValueError("Incomplete heritage list")
    return dict(countries), len(seen), unassigned


def bahrain(path, slug):
    from .facility_sources import site

    result = []
    kind, accepted = BHR[slug]
    seen = set()
    for row in json.loads(path.read_bytes()):
        if row["subtype"] not in accepted:
            if (
                slug == "universities-and-training-institutes"
                and row["subtype"] == "TRAINING INSTITUTES"
            ):
                continue
            raise ValueError("Unexpected facility subtype")
        uid = row["n"]
        x, y = row["location"]["lon"], row["location"]["lat"]
        area = row["governorate"]
        if (
            not 50 < x < 51
            or not 25 < y < 27
            or uid in seen
            or int(uid) != uid
            or area not in {"CAPITAL", "NORTHERN", "SOUTHERN", "MUHARRAQ"}
        ):
            raise ValueError("Invalid Bahrain inventory")
        seen.add(uid)
        s = site(f"BHR:{slug}:{int(uid)}", row["name"], kind, x, y, "Bahrain Open Data")
        s.update(
            region=area,
            aliases=[row["l_sm"]],
            ownership=slug.split("-")[0] if kind == "school" else "unknown",
        )
        result.append(s)
    if not result:
        raise ValueError("Empty inventory")
    return result


def france(path, detailed=False):
    seen = {}
    levels = defaultdict(set)
    for r in json.loads(path.read_bytes()):
        if (
            r["type_etablissement"] not in {"Ecole", "Collège", "Lycée"}
            or r["code_region"] == "00"
        ):
            continue
        key = r["identifiant_de_l_etablissement"]
        entry = r["code_region"], r["statut_public_prive"]
        levels[key].add(r["type_etablissement"])
        if (
            not re.fullmatch("[0-9A-Z]{8}", key)
            or not re.fullmatch("[0-9]{2}", entry[0])
            or seen.setdefault(key, entry) != entry
        ):
            raise ValueError("Invalid establishment or region")
    if len(seen) < 50000:
        raise ValueError("Partial directory")
    if detailed:
        return Counter(
            (*pair, next(iter(levels[k])) if len(levels[k]) == 1 else "Mixed")
            for k, pair in seen.items()
        )
    return Counter(region for region, _ in seen.values())


def qatar(path, regional):
    from datetime import date

    rows = {}
    for r in json.loads(path.read_bytes()):
        first, last = map(int, r["year"].split("-"))
        value = r["number_of_schools"]
        area = r["municipality"] if regional else ""
        key = last, area, r["level_of_education"], r["type_of_school"]
        if (
            last != first + 1
            or last > date.today().year
            or key in rows
            or type(value) is not int
            or value < 0
            or (regional and not re.fullmatch("[A-Za-z ]{2,60}", area))
        ):
            raise ValueError("Invalid school table")
        rows[key] = value
    if not rows:
        raise ValueError("Empty table")
    return rows


def india(path, universities):
    text = " ".join(
        re.sub("<[^>]*>", " ", path.read_text(encoding="utf-8-sig")).split()
    )
    if universities:
        result = {}
        for kind, key in (
            ("Central", "central"),
            ("State", "state"),
            ("Deemed to be", "deemed"),
            ("Private", "private"),
        ):
            values = set(
                re.findall(r"\b" + kind + r" Universities ([0-9]{1,5})\b", text)
            )
            if len(values) != 1 or int(next(iter(values))) == 0:
                raise ValueError("University series changed")
            result["ugc_" + key + "_universities"] = int(values.pop())
        result["ugc_universities"] = sum(result.values())
        return result
    if (
        "09 FEB 2026" not in text
        or "3686 centrally protected monuments" not in text
        or "52 archaeological site museums" not in text
    ):
        raise ValueError("Review changed ASI release")
    return {"asi_site_museums": 52, "asi_protected_monuments": 3686}


def feeds():
    for metric, url in WD.items():
        yield metric, "", [(url, "json", lambda p, k=metric: wikidata(p, k))]
    yield (
        "UNESCO WHC",
        "",
        [
            (WHC + suffix, "json", heritage)
            for suffix in (
                "?select=id_no%2Ciso_codes%2Ccategory%2Cdate_inscribed%2Cname_en",
                "",
            )
        ],
    )
    yield "France education", "FRA", [(FRANCE, "json", lambda p: france(p, True))]
    yield "India UGC", "IND", [(UGC, "official_page", lambda p: india(p, True))]
    yield "India ASI", "IND", [(ASI, "official_page", lambda p: india(p, False))]
    for slug in BHR:
        yield (
            "Bahrain " + slug,
            "BHR",
            [(BH + slug + "/exports/json", "json", lambda p, k=slug: bahrain(p, k))],
        )
    for slug, local in ((SCHOOL, False), (MUNICIPAL, True)):
        yield (
            "Qatar " + ("municipalities" if local else "schools"),
            "QAT",
            [(QA + slug + "/exports/json", "json", lambda p, r=local: qatar(p, r))],
        )
