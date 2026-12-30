"""Profile-local observation ledger. Network collection never holds the SQLite write lock."""

import json
import re
import sqlite3
from contextlib import closing, contextmanager
from datetime import date, datetime, timezone
from urllib.parse import urlsplit

from .coverage_editions import EDITIONS
from .coverage_matrix import EDUCATION_MAP, LEVEL, NAMES, UNITS, observations
from .coverage_world import collect
from .facility_indicators import FIELDS
from .facility_counts import ROUTES as FACILITY_ROUTES, integrate
from .geo_store import Cache, safe_url
from .health_data import number
from .hospital_updates import PDF
from .hospital_evidence import EDITIONS as HOSPITAL_EDITIONS
from .hospital_national import RECORDS as NATIONAL_HOSPITALS
from .hospital_sources import TABLES as HOSPITAL_TABLES
from .psa_facilities import TABLES
from .singapore_schools import METRICS as SG_METRICS, MOE, REGIONAL

# Empty country lists denote shared bulk tables.
ROUTES = {
    MOE: ("SGP", " ".join(SG_METRICS)), REGIONAL: ("SGP", " ".join(SG_METRICS)),
    "SP.POP.TOTL": ("", "population"),
    "WPP2024": ("", "population un_population_2023"),
    "WHS6_102": ("", "beds_per_10000"),
    "HWF_0002": ("", "doctors"),
    "HWF_0007": ("", "nurses_midwives"),
    "UIS": ("", "primary_ger_pct"),
    "UIS archive": ("", "primary_ger_pct"),
    "Rwanda MOH": ("RWA","hospitals"),
    "Palestine PCBS": ("PSE","hospitals"),
    "OECD": ("", "hospitals"),
    "WHO Europe HFA_471": ("", "hospitals"),
    "CAPMAS": ("EGY", "hospitals"),
    "CMS records": ("USA", "medicare_ids_release_year"),
    "IBGE 6579": ("BRA", "population_estimate"),
    "MY MOH": ("MYS", "public_beds"),
    "RBI Table 24": ("IND", "government_hospitals_unreconciled"),
    "Geoscience Australia": ("AUS", "operational_ambulance_station_records"),
    "Jordan DOS 2025": ("JOR","hospitals hospital_beds private_hospitals other_government_hospitals ministry_hospitals"),
    "Qatar hospital catalogue": ("QAT","hospitals private_hospitals public_hospitals"),
    "Bahrain catalogue": ("BHR", "hospitals private_hospitals public_hospitals"),
    "Lai Chau government": ("VNM", "hospitals"),
    "Bahrain NHRA": ("BHR", "hospitals private_hospitals public_hospitals"),
    "Qatar Open Data": ("QAT", "hospitals private_hospitals public_hospitals"),
    "Singapore MOH": (
        "SGP",
        "acute_hospitals community_hospitals psychiatric_hospitals pharmacies",
    ),
    "Eurostat": ("", "available_hospital_beds"),
    "PAHO": ("", "beds_all_settings icu_beds"),
    "PAHO index": ("", "beds_all_settings icu_beds"),
    "UNICEF": ("", "institutional_deliveries_pct"),
    "HDX": ("", "mapped"),
    "eHealth Africa via HDX": ("NGA", "facility_records"),
}
ROUTES.update({k: (" ".join(v[-1]), "hospitals") for k,v in HOSPITAL_EDITIONS.items()})
ROUTES.update({k: (v[0], "hospitals") for k,v in NATIONAL_HOSPITALS.items()})
ROUTES.update({k: (v[0], "hospitals") for k, v in HOSPITAL_TABLES.items()})
ROUTES.update({k: ("", v) for k, v in FIELDS.items()})
ROUTES.update({k: (v[0], " ".join(v[-1])) for k, v in EDITIONS.items()})
ROUTES.update({k: (" ".join(v[-1]), "hospitals") for k, v in PDF.items()})
for _source, (_, _keys) in TABLES.items():
    ROUTES[_source] = ROUTES[_source + " dimensions"] = ("PHL", " ".join(_keys))
FACILITY_METRICS = {m for _, keys in FACILITY_ROUTES.values() for m in keys.split()}
FACILITY_METRICS.update(SG_METRICS)
FACILITY_METRICS.update(key for _, keys in TABLES.values() for key in keys)
INDICATORS = sorted({m for _, fields in ROUTES.values() for m in fields.split()}
                    | FACILITY_METRICS | {"facility_counts", "mapped_education"})


def selected(source, country, metric):
    if source.startswith("HOT "):
        return metric == "mapped" and (not country or country == source[4:])
    countries, fields = ROUTES[source]
    if metric == "facility_counts":
        if "hospitals" in fields.split():
            return not country or not countries or country in countries.split()
        if source in (MOE, REGIONAL):
            return country in ("", "SGP")
        return source.startswith("PSA ") and country in ("", "PHL")
    return (not country or not countries or country in countries.split()) and (
        not metric or metric in fields.split()
    )


def freshness(year, today=None):
    if not year:
        return "undated"
    age = (today or date.today()).year - int(year)
    return (
        "future"
        if age < 0
        else "recent"
        if age <= 5
        else "legacy"
        if age <= 10
        else "historical"
    )


@contextmanager
def ledger(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=5)) as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS current(id TEXT PRIMARY KEY,payload TEXT,checked TEXT);
        CREATE TABLE IF NOT EXISTS revisions(id TEXT,payload TEXT,stamp TEXT,reason TEXT);
        CREATE TABLE IF NOT EXISTS history(iso TEXT,metric TEXT,year INTEGER,value REAL,source TEXT,digest TEXT,url TEXT,retrieved TEXT,
          PRIMARY KEY(iso,metric,year,source,digest));
        CREATE TABLE IF NOT EXISTS runs(stamp TEXT, country TEXT, metric TEXT, failures TEXT);
        """)
        yield db


def identity(row):
    return json.dumps(
        [row[k] for k in ("iso3", "administrative_level", "area", "indicator")],
        ensure_ascii=False,
    )


def reason(row, previous):
    key = row["indicator"]
    year = row["observation_year"]
    if row["iso3"] not in NAMES or not key or row["unit"] != UNITS.get(key, "count"):
        return "scope or unit"
    if bool(row["area"]) != (row["administrative_level"] != "national") or (
        row["area"] and row["administrative_level"] not in LEVEL.values()
    ):
        return "administrative key"
    if year is not None and (
        type(year) != int or not 1900 <= year <= date.today().year
    ):
        return "period"
    if (
        row["area"]
        and row["administrative_level"] == "NUTS2"
        and not re.fullmatch("[A-Z]{2}[A-Z0-9]{2}", row["area"])
    ):
        return "regional code"
    if (
        row["area"]
        and row["administrative_level"] == "local government area"
        and not re.fullmatch(r"[0-9]+ .+ / .+", row["area"])
    ):
        return "regional code"
    if (
        not row.get("publisher")
        or not row.get("retrieval_date")
        or not re.fullmatch("[0-9a-f]{64}", row.get("sha256") or "")
    ):
        return "provenance"
    try:
        safe_url(row["source_url"] or "")
        number(row["value"], row["unit"] in ("people", "count", "registered IDs"))
    except ValueError:
        return "invalid value or source"
    if "review" in row["validation_status"] or "stale" in row["validation_status"]:
        return "unreconciled or stale"
    if (
        key == "hospitals"
        and not row["area"]
        and row["source_category"]
        not in ("official national statistics", "international compilation")
    ):
        return "incompatible scope"
    if previous:
        old = previous["observation_year"] or 0
        if (year or 0) < old:
            return "older edition"
        if (
            previous["source_category"] != row["source_category"]
            or previous["publisher"] != row["publisher"]
        ):
            return "source change"
        inventory = row["source_category"] == "facility inventory"
        newer_map = key in EDUCATION_MAP and row["snapshot_date"] > previous["snapshot_date"]
        if key in EDUCATION_MAP and row["snapshot_date"] < previous["snapshot_date"]:
            return "older snapshot"
        if inventory and (not row["revision_date"] or
                          row["revision_date"] < (previous["revision_date"] or "")):
            return "older inventory"
        if previous["value"] != row["value"]:
            if old == (year or 0) and not newer_map and not (inventory and row["revision_date"] > (previous["revision_date"] or "")):
                return "revision"
            if abs(row["value"] - previous["value"]) > 0.35 * previous["value"]:
                return "large change"
    return ""


def commit(
    db, rows, check, country="", metric="", failures=(), history=(), receipts=None
):
    """All current pointers and revisions change together, including on process death."""
    stamp = datetime.now(timezone.utc).isoformat()
    counts = {"changed": 0, "review": 0, "unchanged": 0}
    seen = set()
    with db:
        db.execute("BEGIN IMMEDIATE")
        for row in rows:
            check()
            if row["value"] is None or (country and row["iso3"] != country):
                continue
            name = row["indicator"]
            if (
                metric
                and name != metric
                and not (metric == "mapped_education" and name in EDUCATION_MAP)
                and not (metric == "facility_counts" and (name in FACILITY_METRICS or row["publisher"] in receipts))
                and not (metric == "mapped" and name.startswith("osm_"))
            ):
                continue
            uid = identity(row)
            if uid in seen:
                raise ValueError("Duplicate update key")
            seen.add(uid)
            prior = db.execute(
                "SELECT payload FROM current WHERE id=?", (uid,)
            ).fetchone()
            prev = json.loads(prior[0]) if prior else None
            why = reason(row, prev)
            payload = json.dumps(row, ensure_ascii=False, allow_nan=False)
            if why:
                counts["review"] += 1
                exists = db.execute(
                    "SELECT 1 FROM revisions WHERE id=? AND payload=? AND reason=? LIMIT 1",
                    (uid, payload, why),
                ).fetchone()
                if not exists:
                    db.execute(
                        "INSERT INTO revisions VALUES (?,?,?,?)",
                        (uid, payload, stamp, why),
                    )
                continue
            if prev and (
                "bundled_snapshot" in row["validation_status"]
                or "prior edition" in row["validation_status"]
            ):
                counts["unchanged"] += 1
                continue
            if (
                prev
                and prev["sha256"] == row["sha256"]
                and prev["value"] == row["value"]
                and prev["observation_year"] == row["observation_year"]
            ):
                counts["unchanged"] += 1
            else:
                if prior:
                    db.execute(
                        "INSERT INTO revisions VALUES (?,?,?,?)",
                        (uid, prior[0], stamp, "previous"),
                    )
                counts["changed"] += 1
            checked = stamp
            if (
                "bundled_snapshot" in row["validation_status"]
                or "prior edition" in row["validation_status"]
            ):
                checked = row["retrieval_date"]
            db.execute(
                "INSERT OR REPLACE INTO current VALUES (?,?,?)", (uid, payload, checked)
            )
        for i, (iso, name, y, value, source) in enumerate(history):
            if i % 512 == 0:
                check()
            if (country and iso != country) or (metric and metric != name and metric != "facility_counts"):
                continue
            receipt = receipts[source]
            db.execute(
                "INSERT OR IGNORE INTO history VALUES(?,?,?,?,?,?,?,?)",
                (
                    iso,
                    name,
                    y,
                    value,
                    source,
                    receipt["sha256"],
                    receipt["url"],
                    receipt["retrieved"],
                ),
            )
        db.execute(
            "INSERT INTO runs VALUES(?,?,?,?)",
            (stamp, country, metric, json.dumps(failures)),
        )
        check()
    return counts


class RefreshCache:
    def __init__(self, root, manual, offline, intervals):
        self.root, self.manual, self.offline, self.intervals = (
            root,
            manual,
            offline,
            intervals,
        )

    def fetch(self, url, kind, check, *, validate):
        host = urlsplit(url).hostname
        days = self.intervals.get(
            host, 30 if kind in ("health_pdf", "wpp", "zip") else 7
        )
        cache = Cache(
            self.root,
            days=days,
            download_mb=50,
            retries=1,
            offline=self.offline,
            refresh=self.manual and not self.offline,
        )
        return cache.read_series(url, kind, check, validate=validate)


def update(
    root,
    cache_root,
    check,
    country="",
    metric="",
    manual=False,
    offline=False,
    intervals=None,
):
    if country and country not in NAMES or metric and metric not in INDICATORS:
        raise ValueError("Unknown refresh scope")
    history = []
    cache = RefreshCache(cache_root, manual, offline, intervals or {})
    audit = collect(
        cache,
        check,
        metric == "mapped",
        history=history,
        include=lambda key: selected(key, country, metric),
    )
    if not metric and not country:
        from .official_watch import watch
        watch(cache, audit, check)
    if metric == "mapped_education":
        from .facility_discovery import discover
        discover(cache, audit, check, True, education_only=True, country=country)
    if metric in ("", "facility_counts") or metric in FACILITY_METRICS:
        integrate(cache, audit, check, country, "" if metric == "facility_counts" else metric)
    if metric in ("", "facility_counts"):
        from .service_inventory import collect_services
        collect_services(cache, audit, check, country, history)
    with ledger(root / "statistics.sqlite") as db:
        result = commit(
            db,
            observations(audit),
            check,
            country,
            metric,
            audit["failures"],
            history,
            audit["receipts"],
        )
        if "services" in audit:
            from .place_cards import export_current
            result["cards"]=export_current(db,root,audit["as_of"],check)
    if "services" in audit:
        from .geo_resume import atomic
        target="services-"+(country or "world")+("-partial" if audit["failures"] else "")+".json"
        atomic(root / target, {k:audit[k] for k in ("as_of","services","service_review","refresh_priorities","receipts","failures")})
        result["service_report"]=target
    if "official_watch" in audit:
        from .geo_resume import atomic
        complete = {"UNSD directory", "UIS definitions", "WHO definitions", *FIELDS} <= audit["receipts"].keys()
        target = "official-watch.json" if complete else "official-watch-partial.json"
        atomic(root / target, {k: audit[k] for k in (
            "as_of", "official_watch", "official_catalogues", "receipts", "failures"
        )})
        result["watch_report"] = target
    if metric == "hospitals":
        result["hospital_editions"] = {
            k: dict(v, receipt=audit["receipts"][k])
            for k,v in audit["hospital_archive"].items()
        }
    return dict(result, failures=audit["failures"], sources=len(audit["receipts"]))
