"""Strict, JSON-only rules shared by preview and validation."""

import math


def policy(o):
    if not isinstance(o, dict) or o.keys() - set(
        "mode approved repair precision numeric required id transform replacements near language".split()
    ):
        raise ValueError("Unknown quality option")
    if o.get("mode", "preview") not in ("preview", "safe", "advanced") or o.get(
        "language", "en"
    ) not in ("en", "ar"):
        raise ValueError("Invalid mode or language")
    if any(type(o.get(k, False)) is not bool for k in ("approved", "repair")):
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
    repl = o.get("replacements", {})
    if not isinstance(repl, dict) or not all(
        isinstance(d, dict)
        and all(isinstance(s, str) and s.strip() for s in d.values())
        for d in repl.values()
    ):
        raise ValueError("Invalid replacement table")
    if o.get("mode") == "advanced" and not o.get("approved"):
        raise ValueError("Advanced mode needs approved=true")
    return o
