"""Hospital D. One durable checkpoint per publisher. No dependency on Qt."""

import csv
import hashlib
import json
import re
import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from .coverage_matrix import observations
from .coverage_refresh import ROUTES, RefreshCache, reason, selected
from .coverage_world import COUNTRIES, collect
from .geo_store import GeoError, NetworkError, PermanentError, Throttled
from .recovery import acquire

PINS = {
    "hospital_matrix": "762a34ef4e01e972842dc590f47768bb2c080aa3cd37b953a8f785dc3e551e21",
    "regional": "4e8e43e313e23c6b60e8f5699c6d7a9866a7df119021fa11a3dab4f66ac9ad69",
    "categories": "2e8ef1804ed9ba5f16a4474e5a2a9b5bed619c82d338a0d064673162f94a48c4",
}
PERIOD = {"daily": 1, "weekly": 7, "monthly": 30}
SOURCES = tuple(
    k
    for k in ROUTES
    if selected(k, "", "hospitals") and k != "PSA hospitals dimensions"
)
CLOSED = {"EGY", "TZA", "BDI", "VUT", "ZWE", "IDN", "JOR", "PHL"}


def stamp():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, allow_nan=False)


def baseline(folder):
    result = {}
    for name, pin in PINS.items():
        raw = (Path(folder) / (name + ".json")).read_bytes()
        if hashlib.sha256(raw).hexdigest() != pin:
            raise ValueError("Hospital C reference checksum mismatch")
        result[name] = json.loads(raw)
    index = {r["iso3"]: r for r in result["hospital_matrix"]}
    if sorted(index) != COUNTRIES:
        raise ValueError("Invalid index")
    return index, result["regional"], result["categories"]


@contextmanager
def session(root):
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    path = root / "hospital.sqlite"
    if path.is_symlink():
        raise ValueError("Linked database")
    with acquire(root), closing(sqlite3.connect(path, timeout=3)) as db:
        db.executescript("""
        PRAGMA synchronous=FULL;
        CREATE TABLE IF NOT EXISTS editions(iso TEXT,year INTEGER,body TEXT,stamp TEXT,PRIMARY KEY(iso,year));
        CREATE TABLE IF NOT EXISTS areas(iso TEXT,area TEXT,year INTEGER,body TEXT,stamp TEXT,PRIMARY KEY(iso,area,year));
        CREATE TABLE IF NOT EXISTS checks(scope TEXT,source TEXT,stamp TEXT,success TEXT,result TEXT,PRIMARY KEY(scope,source));
        CREATE TABLE IF NOT EXISTS queue(id TEXT PRIMARY KEY,stamp TEXT,body TEXT);
        CREATE TABLE IF NOT EXISTS checkpoint(job TEXT PRIMARY KEY,pending TEXT);
        """)
        if db.execute("PRAGMA quick_check").fetchone() != ("ok",):
            raise ValueError("Invalid ledger")
        yield db


def current(db, seed):
    result = seed.copy()
    for iso, body in db.execute("SELECT iso,body FROM editions ORDER BY year"):
        result[iso] = json.loads(body)
    return result


def anomalies(old, row, areas, expected, sectors):
    """Require the same definition and partition. No inference from partial coverage."""
    why = reason(row, None)
    if why:
        return [why]
    if (
        row["indicator"] != "hospitals"
        or row["iso3"] != old["iso3"]
        or type(row["value"]) is not int
        or row["value"] < 0
    ):
        return ["invalid hospital observation"]
    year = row["observation_year"]
    v = row["value"]
    issues = []
    if not year or old["status"] != "annual series":
        issues.append("unverified scope or period")
    if old["publisher"] != row["publisher"] or old["scope"] != row["source_category"]:
        issues.append("alternative publisher or scope")
    if year and year < datetime.now(timezone.utc).year - 5:
        issues.append("older than five years")
    if year and old["year"] and year < int(old["year"]):
        issues.append("older edition")
    if old["hospitals"] != "":
        prior = int(old["hospitals"])
        if v != prior and year == old["year"]:
            issues.append("revision")
        if abs(v - prior) > 0.35 * prior:
            issues.append("large change")
    if row["confidence_evidence"] != old["definition"]:
        issues.append("changed definition")
    if expected or areas:
        keys = [(x["administrative_level"], x["area"]) for x in areas]
        if len(set(keys)) != len(keys) or set(keys) != {
            (x["administrative_level"], x["area"]) for x in expected
        }:
            issues.append("boundary keys changed")
        if any(
            x["observation_year"] != year
            or x["publisher"] != row["publisher"]
            or x["value"] is None
            for x in areas
        ):
            issues.append("incompatible regional partition")
        elif row["iso3"] in CLOSED and sum(x["value"] for x in areas) != v:
            issues.append("regional imbalance")
    if sectors:
        if any(s["year"] != year for s in sectors):
            issues.append("sector year mismatch")
        if len({s["category"] for s in sectors}) != len(sectors):
            issues.append("duplicate category")
        if any(s["value"] is None or not 0 <= s["value"] <= v for s in sectors):
            issues.append("invalid sector")
        elif {s["category"] for s in sectors} == {"government", "private"} and sum(
            s["value"] for s in sectors
        ) != v:
            issues.append("ownership imbalance")
    return issues


def suggested_fields(path, url=""):
    """Inspect a rejected byte prefix as inert text. Never follow URLs or emit data."""
    with path.open("rb") as f:
        text = f.read(131072).decode("utf-8-sig", "replace")
    if "\x00" in text or text.startswith(("%PDF", "PK")):
        return {}
    headings = re.findall(r"(?is)<th\b[^>]*>([^<>]{1,90})</th>", text)
    if not headings:
        headings = (
            next(csv.reader([text.splitlines()[0][:4096]]), []) if text.strip() else []
        )
    patterns = {
        "measure": "hospit|hôpit|مستشف|医院",
        "year": "year|period|ano|année|سنة|عام",
        "area": "country|region|province|district|area|منطقة|محافظة",
    }
    hints = {
        k: [i + 1 for i, h in enumerate(headings) if re.search(v, h, re.IGNORECASE)]
        for k, v in patterns.items()
    }

    if url:
        leads = set()
        for href in re.findall(r"""(?i)href\s*=\s*['"]([^'"<>\s]{1,512})['"]""", text):
            link = urlsplit(urljoin(url, href))
            if (
                link.scheme == "https"
                and link.netloc == urlsplit(url).netloc
                and not link.query
                and re.search(
                    r"(?i)hospital|health|statistics|publication|مستشف|صحة", link.path
                )
            ):
                leads.add(link._replace(fragment="").geturl())
                if len(leads) == 8:
                    break
        if leads:
            hints["same_origin_review_only"] = sorted(leads)
    return hints


class Diagnostics(RefreshCache):
    @contextmanager
    def fetch(self, url, kind, check, *, validate):
        hints = {}

        def inspect(path):
            try:
                validate(path)
            except GeoError:
                try:
                    hints.update(suggested_fields(path, url))
                except (csv.Error, OSError, ValueError):
                    pass
                raise

        try:
            with super().fetch(url, kind, check, validate=inspect) as pair:
                yield pair
        except GeoError as exc:
            code = None
            if isinstance(exc, PermanentError):
                code = exc.http
                issue = "certificate" if "ertificate" in str(exc) else "permanent"
            elif isinstance(exc, NetworkError):
                code = exc.diagnostic["http"]
                issue = "throttled" if isinstance(exc, Throttled) else "transient"
            else:
                issue = "schema/integrity or unavailable"
            self.events.append(
                {"url": url, "reason": issue, "http": code, "columns_for_review": hints}
            )
            raise


def inspect_source(cache, key, check, country):
    cache.events = []
    audit = collect(
        cache,
        check,
        include=lambda k: (
            k == key or (key == "PSA hospitals" and k == key + " dimensions")
        ),
    )
    # Avoid expanding every unrelated metric in every country for each publisher.
    needed = {x["iso"] for x in audit["regional"]}
    for field in ("facility_counts", "service_rows"):
        needed.update(x[0] for x in audit.get(field, ()))
    audit["countries"] = [
        r
        for r in audit["countries"]
        if r.get("hospitals") is not None or r["iso"] in needed
    ]
    records = [
        r
        for r in observations(audit)
        if r["indicator"] == "hospitals"
        and (not country or r["iso3"] == country)
        and r["value"] is not None
    ]
    return records, audit["receipts"], cache.events or audit["failures"]


def enqueue(db, now, body):
    raw = encode(body)
    db.execute(
        "INSERT OR IGNORE INTO queue VALUES (?,?,?)",
        (hashlib.sha256(raw.encode()).hexdigest(), now, raw),
    )


def apply_source(
    db, seed, regions, facets, key, rows, receipts, failures, scope, offline, check
):
    now = stamp()
    previous = current(db, seed)
    prior = db.execute(
        "SELECT success FROM checks WHERE scope=? AND source=?", (scope, key)
    ).fetchone()
    live = any(
        t.get("cache") in ("download", "revalidated") and not t.get("stale")
        for t in receipts.values()
    )
    state = (
        "offline"
        if offline
        else "failed"
        if failures or not receipts
        else "live"
        if live
        else "snapshot"
    )
    result = {
        "state": state,
        "failures": failures,
        "receipts": receipts,
        "national": [],
        "verified": [],
        "changed": [],
        "review": 0,
    }
    national = [r for r in rows if not r["area"]]
    if state == "live":
        owners = set(receipts)
        required = {
            iso
            for iso, r in previous.items()
            if (not scope or iso == scope)
            and r["status"] == "annual series"
            and r["publisher"] in owners
        }
        missing = required - {r["iso3"] for r in national}
        if missing:
            state = result["state"] = "failed"
            result["failures"] = failures = [
                {"reason": "missing prior countries", "missing": sorted(missing)}
            ]
    for r in national:
        check()
        iso = r["iso3"]
        old = previous[iso]
        result["national"].append(iso)
        if (
            key in ("CAPMAS", "OECD", "WHO Europe HFA_471")
            and old["publisher"] == r["publisher"]
            and r["confidence_evidence"] == r["publisher"]
        ):
            r = dict(r, confidence_evidence=old["definition"])
        eq = (
            old["year"] == r["observation_year"]
            and old["hospitals"] == r["value"]
            and old["publisher"] == r["publisher"]
        )
        issues = anomalies(
            old,
            r,
            [x for x in rows if x["iso3"] == iso and x["area"]],
            [x for x in regions if x["iso3"] == iso],
            [x for x in facets if x["iso3"] == iso],
        )
        if sum(x["iso3"] == iso for x in national) > 1:
            issues.append("duplicate observation")
        receipt = receipts.get(r["publisher"], {})
        frozen = {
            x["area"]: x["value"]
            for x in regions
            if x["iso3"] == iso and x["observation_year"] == r["observation_year"]
        }
        frozen.update(
            (a, json.loads(b)["value"])
            for a, b in db.execute(
                "SELECT area,body FROM areas WHERE iso=? AND year=?",
                (iso, r["observation_year"]),
            )
        )
        if any(
            x["area"] in frozen and frozen[x["area"]] != x["value"]
            for x in rows
            if x["iso3"] == iso and x["area"]
        ):
            issues.append("regional revision")
        if (not eq or state == "live") and (
            state != "live"
            or receipt.get("stale")
            or receipt.get("cache") not in ("download", "revalidated")
            or receipt.get("sha256") != r["sha256"]
        ):
            issues.append("no fresh validation")
        if (not eq or state == "live") and old["source_url"] != r["source_url"]:
            issues.append("source URL changed")
        if issues:
            if offline:
                continue
            enqueue(
                db, now, {"iso3": iso, "issues": issues, "candidate": r, "source": key}
            )
            result["review"] += 1
        elif state == "live":
            result["verified"].append(iso)
            if not eq:
                body = dict(
                    old,
                    hospitals=r["value"],
                    year=r["observation_year"],
                    source_url=r["source_url"],
                    retrieved=r["retrieval_date"],
                    sha256=r["sha256"],
                    evidence=r["validation_status"],
                    origin="Hospital D",
                )
                db.execute(
                    "INSERT INTO editions VALUES (?,?,?,?)",
                    (iso, body["year"], encode(body), now),
                )
                result["changed"].append(iso)
    if (
        state == "live"
        and not scope
        and not national
        and key
        not in (
            "PAHO hospital directory",
            "Barbados MOH / PAHO",
            "Marshall Islands / World Bank",
            "Bahrain catalogue",
            "Qatar hospital catalogue",
        )
    ):
        result["state"] = "no matching rows"
    if result["state"] == "no matching rows":
        enqueue(db, now, {"source": key, "iso3": scope, "issues": ["empty response"]})
    if failures and not offline:
        enqueue(
            db,
            now,
            {
                "source": key,
                "iso3": scope,
                "issues": ["source failure"],
                "failures": failures,
            },
        )
    success = now if result["state"] == "live" else prior[0] if prior else None
    if live and not failures and not offline:
        for r in rows:
            if r["area"] and r["iso3"] in result["verified"]:
                db.execute(
                    "INSERT OR REPLACE INTO areas VALUES (?,?,?,?,?)",
                    (r["iso3"], r["area"], r["observation_year"], encode(r), now),
                )
    db.execute(
        "INSERT OR REPLACE INTO checks VALUES (?,?,?,?,?)",
        (scope + (":offline" if offline else ""), key, now, success, encode(result)),
    )
    return result


def refresh(
    root,
    folder,
    *,
    country="",
    offline=True,
    period="weekly",
    intervals=None,
    due=False,
    resume=False,
    check=lambda: None,
    progress=lambda k, i, n: None,
):
    intervals = {} if intervals is None else intervals
    if (
        country
        and country not in COUNTRIES
        or period not in PERIOD
        or not isinstance(intervals, dict)
        or any(k not in SOURCES or v not in PERIOD for k, v in intervals.items())
    ):
        raise ValueError("Invalid scope or schedule")
    seed, regions, facets = baseline(folder)
    with session(root) as db:
        cache = Diagnostics(Path(root) / "cache", not offline, offline, {})
        keys = [k for k in SOURCES if selected(k, country, "hospitals")]
        job = encode([country, offline, period, intervals, due])
        saved = db.execute(
            "SELECT pending FROM checkpoint WHERE job=?", (job,)
        ).fetchone()
        if saved and resume:
            keys = json.loads(saved[0])
            if any(
                k not in SOURCES or not selected(k, country, "hospitals") for k in keys
            ):
                raise ValueError("Invalid checkpoint")
        elif due:
            success = dict(
                db.execute(
                    "SELECT source,success FROM checks WHERE scope=?", (country,)
                )
            )
            keys = [
                k
                for k in keys
                if not success.get(k)
                or datetime.fromisoformat(success[k])
                + timedelta(days=PERIOD[intervals.get(k, period)])
                <= datetime.now(timezone.utc)
            ]
        with db:
            db.execute(
                "INSERT OR REPLACE INTO checkpoint VALUES (?,?)", (job, encode(keys))
            )
        results = {}
        for i, key in enumerate(keys):
            check()
            progress(key, i, len(keys))
            try:
                rows, receipts, failures = inspect_source(cache, key, check, country)
            except (ValueError, KeyError, IndexError, TypeError, UnicodeError) as exc:
                rows, receipts, failures = (
                    [],
                    {},
                    [
                        {
                            "reason": "schema or publisher validation: "
                            + type(exc).__name__
                        }
                    ],
                )
            with db:
                db.execute("BEGIN IMMEDIATE")
                results[key] = apply_source(
                    db,
                    seed,
                    regions,
                    facets,
                    key,
                    rows,
                    receipts,
                    failures,
                    country,
                    offline,
                    check,
                )
                db.execute(
                    "UPDATE checkpoint SET pending=? WHERE job=?",
                    (encode(keys[i + 1 :]), job),
                )
                check()
        with db:
            db.execute("DELETE FROM checkpoint WHERE job=?", (job,))
        return results
