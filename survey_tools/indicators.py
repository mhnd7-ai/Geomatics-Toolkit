"""F8.1 offline indicator catalogue. Source classifications are declarations."""
import hashlib
import json
import math
import re

KINDS = ("official", "other", "synthetic")


def unique(pairs):
    result = {}
    for name, value in pairs:
        if name in result:
            raise ValueError("Duplicate JSON key")
        result[name] = value
    return result


def read(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError("Expected a regular JSON file")
    with path.open("rb") as stream:
        data = stream.read(16 * 1024**2 + 1)
    if len(data) > 16 * 1024**2:
        raise ValueError("Catalogue exceeds 16 MiB")
    obj = json.loads(data.decode("utf-8-sig"), object_pairs_hook=unique)
    if not isinstance(obj, dict):
        raise ValueError("Expected JSON object")
    return obj, hashlib.sha256(data).hexdigest()


def require_text(obj, field):
    value = obj.get(field)
    if not isinstance(value, str) or not value.strip() or len(value) > 256:
        raise ValueError("Invalid " + field)
    return value


def evaluate(source, scope, codes, unit, measure, partial, check):
    if not isinstance(source, dict):
        raise ValueError("Invalid candidate")
    if source.get("scope") != scope or any(type(x) is not int for x in source["scope"][1:]):
        raise ValueError("Country, level or year mismatch")
    if source.get("unit") != unit or source.get("measure") != measure:
        raise ValueError("Unit or measure mismatch")
    for field in ("publisher", "reference", "kind"):
        require_text(source, field)
    if source["kind"] not in KINDS:
        raise ValueError("Unknown source class")
    values = source.get("values")
    if not isinstance(values, dict) or values.keys() - codes:
        raise ValueError("Invalid or foreign area code")
    valid = {}
    for code, value in values.items():
        check()
        if value is None:
            continue
        if type(value) not in (int, float) or abs(value) > 2**53 - 1 or not math.isfinite(value):
            raise ValueError("Invalid numeric value")
        if measure == "count" and (value < 0 or value != int(value)):
            raise ValueError("Invalid count")
        if measure == "percent" and not 0 <= value <= 100:
            raise ValueError("Invalid percentage")
        valid[code] = value
    if not valid or (not partial and len(valid) != len(codes)):
        raise ValueError("Insufficient coverage")
    return valid


def select(catalog, scope, codes, partial=False, check=lambda: None):
    items = catalog.get("indicators")
    if not isinstance(items, list) or not 1 <= len(items) <= 32 or not codes:
        raise ValueError("Expected 1–32 indicators and nonempty boundaries")
    columns, details = {}, {}
    for item in items:
        check()
        if not isinstance(item, dict):
            raise ValueError("Invalid indicator")
        name = require_text(item, "id")
        if not re.fullmatch("[a-z][a-z0-9_]{0,29}", name) or name in columns:
            raise ValueError("Invalid or repeated indicator ID")
        domain = require_text(item, "domain")
        unit = require_text(item, "unit")
        measure = require_text(item, "measure")
        sources = item.get("sources")
        if measure not in ("count", "percent", "number") or not isinstance(sources, list) or not 1 <= len(sources) <= 16:
            raise ValueError("Expected known measure and 1–16 candidates")
        rejected = []
        best = None
        for index, source in enumerate(sources):
            try:
                values = evaluate(source, scope, codes, unit, measure, partial, check)
            except ValueError as exc:
                rejected.append(dict(index=index, reason=str(exc)))
                continue
            rank = (KINDS.index(source["kind"]), -len(values), index)
            if best is None or rank < best:
                best = rank
                columns[name] = values
                details[name] = dict(domain=domain, unit=unit, measure=measure,
                                     publisher=source["publisher"], reference=source["reference"],
                                     declared_kind=source["kind"], selected=index,
                                     matched=len(values), missing=sorted(codes-values.keys()))
        if best is None:
            raise ValueError(name + ": " + "; ".join(r["reason"] for r in rejected))
        details[name]["rejected"] = rejected
    return columns, details
