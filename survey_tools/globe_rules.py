"""Bounded, non-executable atlas filters and deterministic output partitioning."""

from datetime import date
from decimal import Decimal, InvalidOperation
from hashlib import sha256
from .geo_store import GeoError
import json

OPS = (
    "=",
    "!=",
    "contains",
    "starts",
    "ends",
    "one of",
    "null",
    "missing",
    ">",
    ">=",
    "<",
    "<=",
    "before",
    "after",
)


def predicate(tree, depth=0):
    """Compile once per layer. Missing columns never satisfy negative tests."""
    if depth > 6 or not isinstance(tree, list) or not tree:
        raise GeoError("Invalid filter tree")
    if tree[0] in ("AND", "OR"):
        if not 2 <= len(tree) <= 33:
            raise GeoError("Choose 1–32 conditions")
        children = [predicate(c, depth + 1) for c in tree[1:]]
        apply = all if tree[0] == "AND" else any
        return lambda row: apply(rule(row) for rule in children)
    if len(tree) != 3 or not all(isinstance(s, str) and len(s) <= 512 for s in tree):
        raise GeoError("Invalid condition")
    field, op, value = tree
    if not field.strip() or op not in OPS:
        raise GeoError("Unknown field or operator")

    def convert(s):
        if op in OPS[8:12]:
            n = Decimal(s)
            if not n.is_finite():
                raise ValueError("Finite value required")
            return n
        if op in ("before", "after"):
            return date.fromisoformat(s)
        return s

    try:
        limit = convert(value)
    except (ValueError, InvalidOperation) as exc:
        raise GeoError("Expected number or YYYY-MM-DD") from exc

    def test(row):
        if op == "missing":
            return field not in row
        if field not in row:
            return False
        v = row[field]
        if op == "null":
            return v is None
        if v is None:
            return False
        try:
            s = convert(str(v))
        except (ValueError, InvalidOperation):
            return False
        if op == "contains":
            return limit in s
        if op == "starts":
            return s.startswith(limit)
        if op == "ends":
            return s.endswith(limit)
        if op == "one of":
            return s in limit.split("|")
        if op == "=":
            return s == limit
        if op == "!=":
            return s != limit
        if op in (">", "after"):
            return s > limit
        if op in ("<", "before"):
            return s < limit
        if op == ">=":
            return s >= limit
        return s <= limit

    return test


def partitions(rows, mode, categories=()):
    if mode == 4:
        from .globe import TAGS

        if any(name not in TAGS for name in categories):
            raise GeoError("Unknown feature category")
        return {"category-" + name: rows for name in categories}
    groups = {}
    for r in rows:
        fields = (
            (),
            ("iso",),
            ("level",),
            ("iso", "level", "provider", "version", "id"),
        )[mode]
        k = tuple(r[f] for f in fields)
        groups.setdefault(k, []).append(r)
    return {
        ("country", "level", "region")[mode - 1]
        + "-"
        + sha256(json.dumps(k).encode()).hexdigest()[:20]: v
        for k, v in groups.items()
    }


def remote_categories(categories, tree):
    """Only prune exact, known tag values excluded by a necessary condition."""
    from .geo_catalog import TAGS, EXTRA_TAGS

    if not tree:
        return categories
    predicate(tree)

    def possible(node, value):
        if node[0] in ("AND", "OR"):
            combine = all if node[0] == "AND" else any
            return combine(possible(child, value) for child in node[1:])
        if node[0] != "category" or node[1] not in ("=", "one of"):
            return True
        return predicate(node)({"category": value})

    tags = TAGS | EXTRA_TAGS
    return [k for k in categories if not tags[k][1] or possible(tree, tags[k][1])] or categories
