"""Locally verified structural templates. Never learn counts from a source."""

import hashlib
import itertools
import json
import re
from urllib.parse import urlsplit

from .hospital_semantics import (
    box,
    indicator,
    lines,
    number,
    owners,
    phrase,
    terms,
    year_cells,
)

VERSION = 1


def digest(data):
    return hashlib.sha256(
        json.dumps(data, ensure_ascii=False, sort_keys=True, allow_nan=False).encode()
    ).hexdigest()


def identity(url):
    u = urlsplit(url)
    if (
        u.scheme != "https"
        or not u.hostname
        or u.username
        or u.password
        or u.query
        or u.fragment
    ):
        raise ValueError("Exact public HTTPS publisher path required")
    return u.netloc.casefold(), re.sub(r"(?:19|20)\d\d", "{edition}", u.path)


def heading(text):
    value = re.sub(r"[^\w ]", " ", terms(text))
    return " ".join(value.split())


def derive(words, title, labels):
    """Require explicit header anchors and year columns. Coordinates are descriptive only."""
    rows = lines(words)
    hits = []
    for i, row in enumerate(rows):
        nums = [w for w in row if number(w)]
        if not nums or not i:
            continue
        dates = year_cells(rows[i - 1])
        if len(dates) != len(nums) or len(nums) < 2:
            continue
        label = phrase(row[: row.index(nums[0])])
        if heading(label) not in labels or indicator(label) != "hospital":
            continue
        above = heading(phrase([w for line in rows[max(0, i - 6) : i] for w in line]))
        if len(set(owners(above))) or re.search(
            r"\b(?:per|ratio|density|excluding|including|outpatient|percent|rate|districts)\b|نسب",
            above,
        ):
            continue
        if title not in above and title not in " ".join(re.findall("[a-z]+", above)):
            continue
        if any(indicator(w.text) not in ("unknown", "hospital") for w in row):
            continue
        if re.search(r"%|\bper\b|/|نسبة", phrase(row)):
            continue
        if len({v for _, v in dates}) != len(dates):
            continue
        spacing = min(y.cx - x.cx for x, y in itertools.pairwise(nums))
        if any(abs(w.cx - a.cx) > spacing * 0.43 for w, (a, _) in zip(nums, dates)):
            continue
        hits.append((row, label, nums, dates))
    if len(hits) == 1:
        return hits[0]
    return None


def learn(
    words,
    *,
    url,
    iso,
    publisher,
    family,
    title,
    aliases,
    language,
    definition,
    boundary,
    reviewer,
    sha,
    page,
    pages,
    rotation=0,
):
    from .coverage_world import COUNTRIES

    if (
        iso not in COUNTRIES
        or not all(
            isinstance(v, str) and v.strip()
            for v in [
                publisher,
                family,
                title,
                language,
                definition,
                boundary,
                reviewer,
            ]
        )
        or not re.fullmatch("[0-9a-f]{64}", sha)
        or not 1 <= page <= pages
    ):
        raise ValueError("Incomplete verification record")
    anchors = [heading(a) for a in aliases]
    if not anchors or any(
        indicator(a) != "hospital"
        or owners(a) != owners(anchors[0])
        or re.search(r"\d|%|\bper\b", a)
        for a in aliases
    ):
        raise ValueError("Invalid aliases")
    hit = derive(words, heading(title), anchors)
    if not hit:
        raise ValueError("Unverified or ambiguous structure")
    row, label, nums, dates = hit
    if any(not re.fullmatch(r"(19|20)\d\d", v) for _, v in dates):
        raise ValueError("Only explicit Gregorian strips can train this strategy")
    geo = box(row)
    return {
        "schema": VERSION,
        "source": list(identity(url)),
        "iso": iso,
        "publisher": publisher,
        "family": family,
        "language": language,
        "title": heading(title),
        "aliases": anchors,
        "header": heading(label),
        "ownership": owners(label),
        "definition": definition,
        "boundary": boundary,
        "unit": "hospitals",
        "calendar": "gregorian",
        "strategy": "aligned year strip",
        "rules": ["one title", "one exact count row", "one year per column"],
        "geometry": geo,
        "columns": len(nums),
        "direction": dates[0][1] < dates[-1][1],
        "rotation": rotation,
        "fingerprint": digest([geo, heading(label), len(nums), rotation]),
        "verification": {
            "reviewer": reviewer,
            "sha256": sha,
            "page": page,
            "pages": pages,
        },
    }


def match(t, words, context, page, pages, rotation):
    for key in (
        "boundary",
        "definition",
        "language",
        "iso",
        "unit",
        "calendar",
        "family",
        "publisher",
    ):
        if context.get(key) != t[key]:
            return [], "incompatible " + key
    if list(identity(context["url"])) != t["source"]:
        return [], "publisher path"
    hit = derive(words, t["title"], t["aliases"])
    if not hit:
        return [], "title, columns or definition not matched"
    row, label, nums, dates = hit
    if (
        len(nums) != t["columns"]
        or owners(label) != t["ownership"]
        or any(not re.fullmatch(r"(19|20)\d\d", v) for _, v in dates)
    ):
        return [], "period or sector mismatch"
    changes = []
    for key, flag in [
        ("relocated", page != t["verification"]["page"]),
        ("page count", pages != t["verification"]["pages"]),
        ("rotation", rotation != t["rotation"]),
        ("design", box(row) != t["geometry"]),
        ("header", heading(label) != t["header"]),
        ("reordered", (dates[0][1] < dates[-1][1]) != t["direction"]),
    ]:
        if flag:
            changes.append(key)
    return [
        {
            "raw": n.text,
            "raw_year": y,
            "cell_box": box([n]),
            "header": label,
            "page": page,
            "review": "required",
            "template": digest(t),
            "header_box": box([row[0]]),
            "row_box": box(row),
            "table_box": box(row + [a for a, _ in dates]),
            "definition": t["definition"],
            "boundary": t["boundary"],
            "changes": changes,
        }
        for n, (_, y) in zip(nums, dates)
    ], "compatible"


def locate(templates, context, inventory, count, check, emit):
    """Search publisher pages anew, fail closed on duplicate or ambiguous hits."""
    try:
        source = list(identity(context["url"]))
    except ValueError:
        return []
    usable = [
        t
        for t in templates
        if t.get("schema") == VERSION
        and t.get("verification", {}).get("reviewer")
        and t.get("source") == source
        and t.get("iso") == context["iso"]
    ]
    if not usable:
        return []
    matches = []
    for page, rotation, words, _ in inventory:
        check()
        if not any(indicator(w.text) == "hospital" for w in words):
            continue
        for t in usable:
            result, reason = match(t, words, context, page, count, rotation)
            emit(
                {
                    "event": "template_check",
                    "page": page,
                    "result": reason,
                    "template": digest(t),
                }
            )
            if result:
                matches.append(result)
    if len(matches) != 1:
        emit({"event": "rediscover", "reason": "absent or multiple matching tables"})
        return []
    return matches[0]


def audit(rows, *, prior=(), regions=(), limit=0.5):
    """Compare like-for-like only. Region lists must be explicitly supplied."""

    def key(r):
        return tuple(
            str(r.get(k, ""))
            for k in ("iso3", "area", "category", "header", "unit", "calendar", "year")
        )

    old = {key(r): r["value"] for r in prior}
    seen = {}
    for r in rows:
        issues = r.setdefault("issues", [])
        if not all(
            r.get(k) for k in ("source", "sha256", "page", "cell_box", "header")
        ):
            issues.append("missing evidence")
        if type(r.get("value")) is not int or r["value"] < 0:
            issues.append("invalid count")
        if (
            r.get("unit") != "hospitals"
            or indicator(r.get("header", ""), structured=True) != "hospital"
        ):
            issues.append("definition or unit")
        if not r.get("year"):
            issues.append("unresolved period")
        if not r.get("area") and r.get("scope") != "national":
            issues.append("unresolved geography")
        if r.get("scope") == "region" and regions and r.get("area") not in regions:
            issues.append("unknown region")
        k = key(r)
        if k in seen:
            seen[k]["issues"].append("duplicate or competing observation")
            issues.append("duplicate or competing observation")
        seen[k] = r
        if (
            k in old
            and type(r.get("value")) is int
            and abs(r["value"] - old[k]) > limit * max(1, old[k])
        ):
            issues.append("large revision")
        r["review"] = "required"
    for r in rows:
        if not regions or r.get("scope") != "national" or not r.get("year"):
            continue
        group = [
            s
            for s in rows
            if s.get("scope") == "region"
            and key(s)[2:] == key(r)[2:]
            and s.get("iso3") == r.get("iso3")
        ]
        if sorted(s.get("area", "") for s in group) != sorted(regions):
            r["issues"].append("incomplete or overlapping geography")
        elif (
            all(type(s.get("value")) is int for s in group)
            and sum(s["value"] for s in group) != r["value"]
        ):
            r["issues"].append("national and regional discrepancy")
    return rows
