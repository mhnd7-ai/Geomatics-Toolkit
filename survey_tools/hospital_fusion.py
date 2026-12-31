"""Evidence matching is spatial, never a vote on official statistics."""

import re

from .hospital_semantics import indicator, owners, scope, terms


def compatible(a, b):
    for k in ("raw_year", "unit", "area", "ownership", "scope"):
        x, y = a.get(k), b.get(k)
        if x and y and x != y and "local_or_unknown" not in (x, y):
            return False
    return True


def same_cell(a, b):
    x, y, r, s = a["cell_box"]
    l, t, u, v = b["cell_box"]
    return abs((x + r) - (l + u)) < max(60, min(r - x, u - l)) and abs(
        y + s - t - v
    ) < max(60, min(s - y, v - t))


def assess(r):
    score = float(r.get("confidence") or 0)
    if score > 1:
        score /= 100
    return round(
        0.42 * max(0, min(1, score))
        + 0.15 * bool(r.get("header_box"))
        + 0.12 * bool(r.get("observed_year"))
        + 0.08 * bool(r.get("area"))
        + 0.13 * (indicator(r["header"]) == "hospital")
        + 0.10 * bool(r.get("structure")),
        4,
    )


def reconcile(items):
    groups = []
    for item in items:
        group = next(
            (
                g
                for g in groups
                if same_cell(item, g[0])
                and all(a["method"] != item["method"] for a in g)
            ),
            None,
        )
        if group is None:
            groups.append([item])
        else:
            group.append(item)
    for group in groups:
        best = max(group, key=assess)
        conflict = any(
            not compatible(a, b) or a["raw"] != b["raw"] for a in group for b in group
        )
        support = {a["method"] for a in group}
        best["readings"] = [
            {
                k: r.get(k)
                for k in (
                    "layout",
                    "header_corrections",
                    "unit",
                    "scope",
                    "original_token",
                    "observed_year",
                    "detected_calendar",
                    "table_box",
                    "rule",
                    "method",
                    "raw",
                    "header",
                    "area",
                    "raw_year",
                    "ownership",
                    "cell_box",
                    "confidence",
                    "structure",
                    "ocr",
                )
            }
            for r in group
        ]
        best["agreement"] = len(support) > 1 and not conflict
        best["rank_score"] = assess(best)
        best["selection_reason"] = (
            "highest spatial, header, date, geography and recognition evidence within cell"
        )
        if conflict or assess(best) < 0.4:
            best["quarantine"] = "conflicting readings" if conflict else "weak evidence"
            best["warnings"].append(best["quarantine"])
        if any(
            r.get("layout", {}).get("chart_signal") and not r.get("structure")
            for r in group
        ):
            best.setdefault("quarantine", "chart or unstructured graphic")
            best["warnings"].append(
                "Check chart axes and data labels against the original"
            )
        yield best


def annotate(row):
    row.update(
        normalized_text=terms(row["raw"]),
        indicator="hospital",
        statistical_definition=row["header"],
        provider=row["method"],
    )
    row.setdefault(
        "selection_reason",
        "Native layer first"
        if row["method"].startswith("pdf-")
        else "local raster fallback",
    )
    row.setdefault("confidence", None)
    return row


def totals(rows):
    # A subtotal cannot certify national coverage. Only flag contradictory
    # arithmetic where a publisher explicitly defines the partition.
    for r in rows:
        if scope(r["area"]) != "total" or not re.search(
            r"public and private only|public et prive uniquement", terms(r["title"])
        ):
            continue
        parts = [
            s
            for s in rows
            if s["table"] == r["table"]
            and s["raw_year"] == r["raw_year"]
            and s["area"] == r["area"]
            and s["unit"] == r["unit"]
            and owners(s["header"])
        ]
        if (
            len(parts) == 2
            and sorted(s["ownership"] for s in parts) == [["government"], ["private"]]
            and not r["ownership"]
            and all(s["raw"].isdecimal() for s in [r, *parts])
            and sum(int(s["raw"]) for s in parts) != int(r["raw"])
        ):
            for s in [r, *parts]:
                s["quarantine"] = "sector discrepancy"
                s["warnings"].append(s["quarantine"])
