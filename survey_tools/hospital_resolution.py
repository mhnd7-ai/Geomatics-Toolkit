"""Review-only linkage and reconciliation. Never infer operation from a building."""

import math
from collections import defaultdict
from itertools import product

from .coverage_matrix import NAMES
from .facility_ai import normalize, xyz
from .hospital_extract import clean

LEVELS = ("official", "verified_registry", "mapped", "ai_candidate", "estimated")


def counts(entries):
    """One scope and edition per call. Unknown counts remain unknown."""
    levels = dict.fromkeys(LEVELS)
    scopes = set()
    for row in entries:
        key = row["level"]
        scopes.add(tuple(row[k] for k in ("iso3", "area", "year", "definition")))
        n = row["count"]
        if (
            row["iso3"] not in NAMES
            or key not in levels
            or not row["year"]
            or not row["definition"]
            or len(scopes) != 1
            or levels[key] is not None
            or not row["source"]
            or isinstance(n, bool)
            or not isinstance(n, (int, float))
            or not math.isfinite(n)
            or n < 0
            or (key != "estimated" and type(n) != int)
        ):
            raise ValueError("Ambiguous scope or count")
        if key in ("official", "verified_registry") and row.get("review") != "verified":
            raise ValueError("Reviewed evidence required")
        levels[key] = n
    return levels


def compare(total, parts, expected, reference=None):
    """Only compare a caller-verified partition. Arithmetic never constitutes approval."""
    seen = set()
    expected = tuple(expected)
    if not expected or len(set(expected)) != len(expected):
        raise ValueError("Incomplete control list")
    fields = ("iso3", "year", "calendar", "category", "sha256", "method")
    vals = []
    for item in parts:
        if (
            not item["area"]
            or item["area"] in seen
            or any(total[k] != item[k] for k in fields)
            or not item["year"]
        ):
            raise ValueError("Incompatible or duplicate observation")
        seen.add(item["area"])
        vals.append(item["value"])
    if seen != set(expected) or any(
        type(x) != int or x < 0 for x in [*vals, total["value"]]
    ):
        raise ValueError("Incomplete or invalid partition")
    if reference is not None and (
        any(
            reference[k] != total[k]
            for k in ("iso3", "area", "year", "category", "calendar")
        )
        or reference["sha256"] == total["sha256"]
        or not reference["sha256"]
        or type(reference["value"]) != int
    ):
        raise ValueError("Not independent or comparable")
    return {
        "rows": len(vals),
        "sum": sum(vals),
        "balance": sum(vals) == total["value"],
        "reference_match": None
        if reference is None
        else reference["value"] == total["value"],
        "review": "required",
    }


def keytext(text):
    return normalize(clean(text or "").translate(str.maketrans("أإآى", "اااي")))


def point(row):
    if row.get("lon") is None and row.get("lat") is None:
        return None
    if not all(
        type(row.get(k)) in (float, int) and abs(row[k]) <= bound
        for k, bound in (("lon", 180), ("lat", 90))
    ):
        raise ValueError("Use WGS84 longitude/latitude")
    return xyz(row)


def resolve(rows, check=lambda: None, radius=100):
    """Only collapse unambiguous, compatible IDs in a common issuer namespace."""
    if not 0 < radius <= 5000:
        raise ValueError("Invalid radius in metres")
    by_id = defaultdict(list)
    grid = defaultdict(list)
    grouped = defaultdict(set)
    seen = {}
    positions = {}
    reviews = []
    matches = []
    blocked = set()
    for row in rows:
        check()
        uid = row["uid"]
        if (
            not isinstance(uid, str)
            or not uid.strip()
            or uid in seen
            or row["iso3"] not in NAMES
            or not row["provider"]
        ):
            raise ValueError("Missing or repeated record key")
        seen[uid] = row
        positions[uid] = point(row)
        for k in ("facility_id", "license_number"):
            token = row.get(k)
            if token:
                if (
                    not isinstance(token, str)
                    or not token.strip()
                    or not isinstance(row.get("issuer"), str)
                    or not row["issuer"].strip()
                ):
                    raise ValueError("Document identifier issuer")
                by_id[row["iso3"], row["issuer"], k, token].append(uid)
    # Resolve components as a whole so a bridge record cannot hide a conflicting ID.
    parent = {u: u for u in seen}

    def root(u):
        while parent[u] != u:
            parent[u] = parent[parent[u]]
            u = parent[u]
        return u

    for members in by_id.values():
        first = root(members[0])
        for uid in members[1:]:
            parent[root(uid)] = first
    for uid in seen:
        grouped[root(uid)].add(uid)
    keep = set(seen)
    for members in grouped.values():
        check()
        if len(members) < 2:
            continue
        conflict = [
            k
            for k in (
                "facility_id",
                "license_number",
                "admin",
                "year",
                "category",
                "status",
            )
            if len({seen[u][k] for u in members if seen[u].get(k) not in (None, "")})
            > 1
        ]
        pts = [positions[u] for u in members if positions[u] is not None]
        if (
            pts
            and math.dist(tuple(map(min, zip(*pts))), tuple(map(max, zip(*pts))))
            > radius
        ):
            conflict.append("distance")
        if any(seen[u].get("site_identifier") is not True for u in members):
            conflict.append("identifier scope")
        entry = {
            "members": sorted(members),
            "conflicts": conflict,
            "basis": "issuer-scoped identifier",
        }
        if conflict:
            reviews.append(entry)
            blocked.update(members)
        else:
            matches.append(entry)
            keep.difference_update(entry["members"][1:])
    comparisons = 0
    for uid in sorted(keep - blocked):
        check()
        row = seen[uid]
        p = positions[uid]
        if p is None:
            continue
        names = {keytext(s) for s in [row.get("name"), *row.get("aliases", [])]} - {""}
        address = keytext(row.get("address"))
        cell = tuple(math.floor(v / radius) for v in p)
        for neighbor in product(*(range(c - 1, c + 2) for c in cell)):
            for old, op, aliases, other in grid.get(neighbor, ()):
                comparisons += 1
                if comparisons > 2000000 or len(reviews) > 50000:
                    raise ValueError("Split dense records by area")
                if comparisons % 1024 == 0:
                    check()
                if row["iso3"] != seen[old]["iso3"]:
                    continue
                distance = math.dist(p, op)
                if distance > radius:
                    continue
                reasons = ["proximity"]
                if names & aliases:
                    reasons.append("name")
                if address and address == other:
                    reasons.append("address")
                if row.get("admin") and row["admin"] == seen[old].get("admin"):
                    reasons.append("area")
                if "name" in reasons or "address" in reasons:
                    reviews.append(
                        {"members": [old, uid], "basis": reasons, "metres": distance}
                    )
        grid[cell].append((uid, p, names, address))
    return {"retained": sorted(keep), "exact": matches, "review": reviews}


def context(sites, observations, check=lambda: None, radius=150):
    """Screen local licensed POIs, footprints or raster samples around sites."""
    if not 0 < radius <= 5000:
        raise ValueError("Invalid screening radius")
    grid = defaultdict(list)

    def cell(p):
        return tuple(math.floor(x / radius) for x in p)

    for item in observations:
        check()
        p = point(item)
        if (
            not all(item.get(k) for k in ("source", "license", "uid", "date"))
            or p is None
            or item["kind"] not in {"hospital_poi", "building", "imagery", "population"}
        ):
            raise ValueError("Missing context provenance")
        grid[cell(p)].append((p, item))
    used = set()
    pairs = 0
    for site in sites:
        check()
        p = point(site)
        if p is None:
            raise ValueError("Missing site location")
        found = False
        for adjacent in product(*(range(c - 1, c + 2) for c in cell(p))):
            for other, item in grid.get(adjacent, ()):
                pairs += 1
                if pairs > 2000000:
                    raise ValueError("Split search area")
                distance = math.dist(other, p)
                if distance <= radius:
                    found = True
                    used.add((item["source"], item["uid"]))
                    yield {
                        "site": site["uid"],
                        "context": item,
                        "metres": distance,
                        "status": "nearby evidence only",
                    }
        if not found:
            yield {"site": site["uid"], "status": "no nearby evidence"}
    for group in grid.values():
        for _, item in group:
            if (
                item["kind"] == "hospital_poi"
                and (item["source"], item["uid"]) not in used
            ):
                yield {"context": item, "status": "unmatched mapped candidate"}


def reconcile_sectors(total, parts, partition):
    """Check a documented, exhaustive ownership split for one observation."""
    allowed = {"private", "government"}
    parts = list(parts)
    if (
        not partition.strip()
        or {x["category"] for x in parts} != allowed
        or total["category"] not in {"total", "unspecified"}
    ):
        raise ValueError("Only a documented public/private partition can be checked")
    if any(x["area"] != total["area"] for x in parts):
        raise ValueError("Mixed areas")
    result = compare(
        total,
        [dict(x, area=x["category"], category=total["category"]) for x in parts],
        allowed,
    )
    return dict(result, partition=partition)


def review_passes(cells):
    """One document, all passes. Never combine duplicated OCR readings."""
    grouped = defaultdict(lambda: defaultdict(list))
    for x in cells:
        key = (
            x["sha256"],
            x["iso3"],
            x["page"],
            keytext(x["area"]),
            x["category"],
            x["reference_year"],
        )
        grouped[key][x["method"]].append(x["value"])
    for key, methods in grouped.items():
        values = [v for seq in methods.values() for v in seq]
        state = (
            "conflict"
            if len(set(values)) > 1
            else "incomplete"
            if None in values or len(methods) < 2 or len(values) != len(methods)
            else "agreement only"
        )
        yield {"scope": key, "readings": methods, "state": state, "review": "required"}


def mapped_points(points, source, date, license):
    """Accept the plugin's OSM HOT/Healthsites/HDX site schema as observations only."""
    for row in points:
        if row.get("category") == "hospital":
            yield dict(
                row, source=source, date=date, license=license, kind="hospital_poi"
            )
