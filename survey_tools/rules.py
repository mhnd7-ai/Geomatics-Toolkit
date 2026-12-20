"""Strict, JSON-only rules shared by preview and validation."""

import math


def policy(o):
    if not isinstance(o, dict) or o.keys() - set(
        "near_m sliver_area accepted mode approved repair precision numeric required id transform replacements near language ranges formats population count bounds vertical z_range geometry single overlaps expected_crs units stop vertical_tolerance maps".split()
    ):
        raise ValueError("Unknown quality option")
    tokens = o.get("accepted", [])
    if (
        not isinstance(tokens, list)
        or not all(isinstance(t, str) and len(t) == 64 for t in tokens)
        or len(set(tokens)) != len(tokens)
    ):
        raise ValueError("Invalid review tokens")
    if o.get("mode", "preview") not in ("preview", "safe", "advanced") or o.get(
        "language", "en"
    ) not in ("en", "ar"):
        raise ValueError("Invalid mode or language")
    if any(
        type(o.get(k, False)) is not bool
        for k in ("approved", "repair", "single", "overlaps", "maps")
    ):
        raise ValueError("Expected boolean")
    for key in ("required", "numeric"):
        if not isinstance(o.get(key, []), list) or not all(
            isinstance(s, str) and s for s in o.get(key, [])
        ):
            raise ValueError("Expected field names")
    if not isinstance(o.get("id", ""), str) or o.get("transform", "trim") not in (
        "trim",
        "upper",
        "lower",
        "casefold",
    ):
        raise ValueError("Invalid text rules")
    if type(o.get("precision", 0)) is not int or not 0 <= o.get("precision", 0) <= 15:
        raise ValueError("Invalid decimal places")
    n = o.get("near", 0)
    if type(n) not in (float, int) or not 0 <= n < math.inf:
        raise ValueError("Invalid native XY tolerance")
    if "near_m" in o and n:
        raise ValueError("Specify only one proximity unit")
    for k in ("near_m", "sliver_area"):
        if type(o.get(k, 0)) not in (int, float) or not 0 <= o.get(k, 0) < math.inf:
            raise ValueError("Invalid tolerance")
    repl = o.get("replacements", {})
    if not isinstance(repl, dict) or not all(
        isinstance(d, dict)
        and all(isinstance(s, str) and s.strip() for s in d.values())
        for d in repl.values()
    ):
        raise ValueError("Invalid replacement table")
    if o.get("mode") == "advanced" and not o.get("approved"):
        raise ValueError("Advanced mode needs approved=true")
    if (
        o.get("stop", "critical") not in ("critical", "errors", "approved")
        or o.get("stop") == "approved"
        and not o.get("approved")
    ):
        raise ValueError("Invalid stop policy")
    for name in ("bounds", "z_range"):
        if name in o and (
            not isinstance(o[name], list)
            or len(o[name]) != (4 if name == "bounds" else 2)
            or not all(type(v) in (float, int) and math.isfinite(v) for v in o[name])
        ):
            raise ValueError("Invalid bounds")
    if not isinstance(o.get("ranges", {}), dict) or not isinstance(
        o.get("formats", {}), dict
    ):
        raise ValueError("Invalid field rules")
    for limits in o.get("ranges", {}).values():
        if (
            not isinstance(limits, list)
            or len(limits) != 2
            or not all(type(v) in (int, float) and math.isfinite(v) for v in limits)
            or limits[0] > limits[1]
        ):
            raise ValueError("Invalid limits")
    if any(
        v not in ("integer", "text", "digits", "number")
        for v in o.get("formats", {}).values()
    ):
        raise ValueError("Invalid format")
    if any(
        k in o and (not isinstance(o[k], str) or not o[k].strip())
        for k in ("count", "population", "vertical", "expected_crs")
    ):
        raise ValueError("Expected reference or field name")
    if o.get("units", "m") not in ("degrees", "m") or o.get(
        "geometry", "point"
    ) not in ("point", "line", "polygon"):
        raise ValueError("Invalid units or geometry")
    if "vertical_tolerance" in o:
        v = o["vertical_tolerance"]
        if (
            not o.get("vertical")
            or type(v) not in (int, float)
            or not 0 <= v < math.inf
        ):
            raise ValueError("Declare Z reference and nonnegative tolerance")
    for key in ("bounds", "z_range"):
        values = o.get(key, [])
        if any(a > b for a, b in zip(values, values[len(values) // 2 :])):
            raise ValueError("Reversed bounds")
    return o
