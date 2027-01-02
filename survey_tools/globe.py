"""Locale-independent selection contracts, search, presets and feature sources."""

import json
import unicodedata as ud
from difflib import SequenceMatcher
from .geo_catalog import TAGS as BASIC, EXTRA_TAGS

TAGS = BASIC | EXTRA_TAGS
from .geo_budget import budget
from .geo_store import GeoError

GROUPS = [
    ("Education", "التعليم", "schools universities colleges kindergarten training"),
    ("Health", "الصحة", "hospitals clinics pharmacies dentists centres"),
    ("Transport", "النقل", "roads railways transit buses airports ports"),
    ("Public services", "الخدمات العامة", "police fire government post"),
    ("Urban", "العمران", "buildings residential commercial industrial"),
    ("Nature", "الطبيعة", "rivers lakes water forests parks coast"),
    (
        "Culture & tourism",
        "الثقافة والسياحة",
        "worship hotels tourism sports library museums",
    ),
]
LABELS = dict(
    zip(
        " ".join(g[2] for g in GROUPS).split(),
        "مدارس جامعات كليات حصانات تدريب مستشفيات عيادات صيدليات أسنان مراكز طرق سكك مواصلات حافلات مطارات موانئ شرطة إطفاء حكومة بريد مبانٍ سكن تجارة صناعة أنهار بحيرات مياه غابات حدائق سواحل عبادة فنادق سياحة رياضة مكتبات متاحف".replace(
            "حصانات", "حضانات"
        ).split(),
    )
)
LABELS.update(
    mosques="مباني المساجد", churches="مباني الكنائس", restaurants="مطاعم",
    cafes="مقاهٍ", attractions="معالم سياحية", factories="مصانع",
    power_plants="محطات توليد الكهرباء", substations="محطات تحويل الكهرباء",
    water_works="محطات مياه", wastewater="محطات معالجة الصرف الصحي",
    water_towers="أبراج مياه", bus_stops="مواقف حافلات",
    railway_stations="محطات قطارات", tram_stops="محطات ترام",
)
GROUPS.extend([
    ("Worship & leisure", "العبادة والترفيه", "mosques churches restaurants cafes attractions"),
    ("Industry & utilities", "الصناعة والمرافق",
     "factories power_plants substations water_works wastewater water_towers"),
    ("Transit stops", "محطات النقل", "bus_stops railway_stations tram_stops"),
])
REFERENCE = {
    k: "https://naturalearth.s3.amazonaws.com/10m_"
    + ("physical" if k in ("lakes", "rivers") else "cultural")
    + "/ne_10m_"
    + v
    + ".zip"
    for k, v in dict(
        roads="roads",
        railways="railroads",
        airports="airports",
        ports="ports",
        lakes="lakes",
        rivers="rivers_lake_centerlines",
    ).items()
}
PROFILE = ["low", "balanced", "high", "custom"]
SOURCES = [
    "coverage",
    "reference",
    "places",
    "local",
    "local_osm",
    "osm",
    "overpass",
    "dem",
    "cover",
    "worldpop",
    "hydro",
    "climate",
    "hydrosheds",
]


def fold(s):
    s = ud.normalize("NFKD", str(s).casefold().translate(str.maketrans("ىةؤئ", "يهوي")))
    return "".join(
        str(ud.decimal(c)) if c.isdecimal() else c
        for c in s
        if c.isalnum() and c != "ـ"
    )


def rank(query, rows, approx=False):
    q = fold(query)
    if not q:
        return list(range(len(rows)))
    matches = []
    for i, words in enumerate(rows):
        if q in words:
            score = 0
        elif any(w.startswith(q) for w in words):
            score = 1
        elif any(q in w for w in words):
            score = 2
        else:
            continue
        matches.append((score, i))
    if not matches and approx and 3 <= len(q) <= 64:
        for i, words in enumerate(rows):
            best = max(
                (
                    SequenceMatcher(None, q, w).ratio()
                    for w in words
                    if abs(len(w) - len(q)) <= 2
                ),
                default=0,
            )
            if best >= 0.8:
                matches.append((-best, i))
    return [i for _, i in sorted(matches)]


def key(r):
    return (r["provider"], r["iso"], r["level"], r["version"], r["id"])


def review(rows):
    seen = set()
    versions = {}
    for r in rows:
        if r.get("parent_review", {}).get("status") == "reject":
            raise GeoError("Rejected local parent link")
        item = key(r)
        if item in seen:
            raise GeoError("Duplicate selection")
        if item[:3] != ("local", "custom", "drawn") and item[3] != versions.setdefault(item[:3], item[3]):
            raise GeoError("Mixed editions")
        seen.add(item)
    return len({r["iso"] for r in rows}), len(rows)


def decode(raw):
    """No file, endpoint, free-form expression or credentials in portable settings."""
    if len(raw) > 4194304:
        raise GeoError("Preset too large")
    d = json.loads(raw)
    if (
        not isinstance(d, dict)
        or set(d) != {"schema", "regions", "settings"}
        or d["schema"] != "atlas/1"
    ):
        raise GeoError("Unknown preset")
    if not isinstance(d["regions"], list):
        raise GeoError("Invalid region list")
    for r in d["regions"]:
        if (
            not isinstance(r, list)
            or len(r) != 5
            or any(
                not isinstance(v, str)
                or not 0 < len(v) <= 256
                or any(ord(c) < 32 for c in v)
                or "://" in v
                for v in r
            )
        ):
            raise GeoError("Invalid reference")
        if r[0] != "local" and (
            r[0] not in ("ne", "hdx", "gb")
            or len(r[1]) != 3
            or not r[1].isascii()
            or not r[1].isalpha()
            or not r[2].isdigit()
            or len(r[2]) > 2
        ):
            raise GeoError("Invalid administrative scope")
    o = d["settings"]
    if not isinstance(o, dict) or set(o) - {"conditions", "partition"} != set(
        "profile chunk memory_mb source categories epsg offline dissolve duplicates atlas download_mb days max_mb preview fallback operation year geometry".split()
    ):
        raise GeoError("Invalid settings")
    if type(o.get("partition", 0)) != int or not 0 <= o.get("partition", 0) <= 4:
        raise GeoError("Invalid grouping")
    if o.get("conditions", []) != []:
        from .globe_rules import predicate

        if len(json.dumps(o["conditions"])) > 8192 or "://" in json.dumps(
            o["conditions"]
        ):
            raise GeoError("Invalid conditions")
        if (
            not isinstance(o["conditions"], list)
            or not o["conditions"]
            or o["conditions"][0] not in ("AND", "OR")
        ):
            raise GeoError("Expected a filter group")
        predicate(o["conditions"])
    if o["source"] not in SOURCES or o["profile"] not in PROFILE:
        raise GeoError("Unknown source or profile")
    cats = o["categories"]
    if not isinstance(cats, list) or not all(
        isinstance(c, str) and c in TAGS for c in cats
    ):
        raise GeoError("Invalid categories")
    for name in ("offline", "dissolve", "duplicates", "atlas"):
        if type(o[name]) != bool:
            raise GeoError("Invalid switch")
    for name, lo, hi in [
        ("epsg", 1, 999999),
        ("download_mb", 1, 4096),
        ("max_mb", 1, 65536),
        ("days", 1, 3650),
        ("preview", 1, 50000),
        ("year", 2000, 2020),
        ("operation", 0, 3),
        ("geometry", 0, 3),
    ]:
        if type(o[name]) != int or not lo <= o[name] <= hi:
            raise GeoError("Invalid limit")
    if o["fallback"] not in ("none", "cache", "osm", "cache_osm"):
        raise GeoError("Invalid fallback")
    if any(type(o[n]) != int or o[n] < 1 for n in ("chunk", "memory_mb")):
        raise GeoError("Invalid budget")
    if o["source"] == "reference" and set(cats) - set(REFERENCE):
        raise GeoError("Unknown reference category")
    budget(o)
    return d


def restore(d, records):
    refs = {key(r): r for r in records}
    missing = [item for item in d["regions"] if tuple(item) not in refs]
    if missing:
        raise GeoError(
            "Reload original layers and editions first: " + str(len(missing))
        )
    rows = [refs[tuple(i)] for i in d["regions"]]
    review(rows)
    return rows
