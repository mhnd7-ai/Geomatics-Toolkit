"""Opt-in, checkpointed adaptive PDF extraction. Nothing enters the official ledger."""

import os
import re
import shutil
import sqlite3
import time
from pathlib import Path

from .document_provider import (
    LocalModels,
    ProviderError,
    capabilities,
    orientation,
    run,
    version,
)
from .document_worker import WEIGHTS
from .hospital_columns import (
    grid_retry,
    hierarchy,
    narrative,
    supplement,
    validated_rows,
)
from .hospital_discovery import discover, inventory
from .hospital_fusion import annotate, reconcile, totals
from .hospital_intelligence import infer, tess
from .hospital_patterns import digest, identity, locate
from .hospital_repair import (
    apply_calendar,
    group_hints,
    partition,
    prose,
    remove_grid,
    strip,
)
from .hospital_semantics import interpret, lines, phrase, terms
from .hospital_state import checkpoint, history, trim
from .hospital_templates import VERIFIED
from .ocr_automation import environment
from .ocr_engine import pdf_length


def merge_bands(rows, bands, emit):
    for b in bands:
        prior = [a for a in rows if a["cell_box"] == b["cell_box"]]
        if prior:
            b["prior_readings"] = prior
            if any(
                a["raw"] != b["raw"]
                or (a.get("raw_year") and a["raw_year"] != b["raw_year"])
                for a in prior
            ):
                b["quarantine"] = "Conflicting header interpretation"
            rows = [a for a in rows if a not in prior]
            emit({"event": "header_reconstruction", "page": b["page"], "prior": prior})
        rows.append(b)
    return rows


def budget(options):
    settings = {"max_mb": 256, "max_model_pages": 4, "timeout": 100, "seconds": 1800}
    for k, v in (options or {}).items():
        if (
            k not in settings
            or type(v) != int
            or not (0 if k in ("max_mb", "max_model_pages") else 1)
            <= v
            <= {
                "max_mb": 4096,
                "max_model_pages": 100,
                "timeout": 300,
                "seconds": 86400,
            }[k]
        ):
            raise ValueError("Invalid adaptive budget")
        settings[k] = v
    return settings


def context_years(rows, image, p, path, local, packs, check, emit):
    if not rows or not any(not r.get("observed_year") for r in rows):
        return
    if "ara" in packs and any(re.search("[ء-ي]", r["header"]) for r in rows):
        prefix = local.directory / "caption"
        run(
            [
                "pdftoppm",
                "-singlefile",
                "-gray",
                "-f",
                str(p),
                "-l",
                str(p),
                "-scale-to",
                "1700",
                str(path),
                str(prefix),
            ],
            check,
        )
        text = run(
            [
                "tesseract",
                str(prefix.with_suffix(".pgm")),
                "stdout",
                "-l",
                "ara",
                "--psm",
                "6",
            ],
            check,
        )
        for r in rows:
            raw = terms(r.get("raw_year", "")).strip(" -–")
            matches = [
                line for line in text.splitlines() if "جدول" in line and "مستشف" in line
            ]
            if len(matches) != 1 or not re.fullmatch(r"1[34]\d\d", raw):
                continue
            spans = re.findall(
                r"عام\s+(1[34]\d{2})\s*ه\s+الي\s+(1[34]\d{2})\s*ه(?![ء-ي])",
                terms(matches[0]),
            )
            if (
                len(spans) == 1
                and spans[0][0] <= raw <= spans[0][1]
                and not r.get("observed_year")
            ):
                r.update(
                    observed_year=int(raw),
                    detected_calendar="hijri",
                    date_context=matches[0],
                    calendar_explicit=True,
                )
                r["warnings"].append("Check OCR calendar against caption")
        emit(
            {
                "event": "caption",
                "language": "ara",
                "page": p,
                "dated": sum(bool(r.get("observed_year")) for r in rows),
            }
        )
    if "fra" in packs and any("hopit" in terms(r["header"]) for r in rows):
        with image.open("rb") as f:
            f.readline()
            size = tuple(map(int, f.readline().split()))
        words = tess(image, "fra", size, check, psm=11)
        apply_calendar(rows, words)
        emit(
            {
                "event": "caption",
                "language": "fra",
                "page": p,
                "dated": sum(bool(r.get("observed_year")) for r in rows),
            }
        )


def adaptive(path, pages, sha, iso, source, cache, options, check, emit):
    emit = emit or (lambda e: None)
    options = dict(options or {})
    registry = options.pop("registry", None)
    profile = options.pop("profile", None)
    templates = VERIFIED
    if registry and profile:
        item = next(history(registry, "template", profile["family"]), None)
        if item:
            templates = [item[1]]
    limits = budget(options)
    if cache and limits["max_mb"]:
        try:
            emit(
                dict(
                    event="cache_usage",
                    **trim(cache, limits["max_mb"] * 1048576, check),
                )
            )
        except (sqlite3.Error, OSError) as exc:
            check()
            emit({"event": "cache_unavailable", "reason": str(exc)})
            cache = None
    start = time.monotonic()

    def poll():
        check()
        if time.monotonic() - start > limits["seconds"]:
            raise TimeoutError("Document budget reached, resume using the same cache")

    env = environment()
    count = pdf_length(path)
    selected = sorted(set(pages if pages is not None else range(1, count + 1)))
    if (
        not selected
        or len(selected) > 5000
        or any(type(p) != int or not 1 <= p <= count for p in selected)
    ):
        raise ValueError("Invalid adaptive pages")
    try:
        family = list(identity(source))
    except ValueError:
        family = []
    matches = {}
    for t in templates:
        if t["iso"] != iso or t["source"] != family:
            continue
        ctx = dict(profile or t, url=source, iso=iso)

        def tables():
            for i in range(1, count + 1, 16):
                yield from inventory(path, i, min(count, i + 15), False)

        for hit in locate([t], ctx, tables(), count, poll, emit):
            matches[(hit["page"], tuple(hit["cell_box"]))] = hit
    scoped = bool(matches)
    allowed = capabilities()["worker"] and limits["max_model_pages"] > 0
    calls = 0
    worker = os.getenv("SURVEY_DOCUMENT_PYTHON", "")
    stamp = Path(worker).stat().st_mtime_ns if allowed else None
    key = digest(
        [
            sha,
            "adaptive-7",
            env,
            stamp,
            WEIGHTS,
            os.getenv("SURVEY_DOCUMENT_PYTHON", ""),
            limits,
            source,
            iso,
            templates,
            profile,
        ]
    )
    with LocalModels(poll, limits["timeout"]) as local:

        def raster(p, partial_layer=False):
            nonlocal calls, allowed
            events = []

            def report(event):
                emit(event)
                events.append(event)

            rows = list(
                discover(
                    path, [p], "auto", "vision", poll, report, adaptive_language=True
                )
            )
            report({"event": "primary", "page": p, "count": len(rows)})
            if (
                rows
                and all(r.get("observed_year") for r in rows)
                and (len(rows) >= 3 or all(r["rule"] != "year strip" for r in rows))
            ):
                return rows
            image = local.directory / "page.pgm"
            run(
                [
                    "pdftoppm",
                    "-singlefile",
                    "-gray",
                    "-f",
                    str(p),
                    "-l",
                    str(p),
                    "-scale-to",
                    "3308",
                    str(path),
                    str(image.with_suffix("")),
                ],
                poll,
            )
            rotated, script = orientation(image, env["packs"], poll)
            repair = []
            signal = any(
                e.get("hospital_terms") or e.get("kind") == "table" for e in events
            )
            grid_checked = False
            if "eng" in env["packs"] and (partial_layer or len(rows) >= 6):
                grid_checked = True
                grid = grid_retry(path, p, image, [], poll, report)
                if grid:
                    report(
                        {
                            "event": "reclassified",
                            "page": p,
                            "prior": [(a["raw"], a["cell_box"]) for a in rows],
                        }
                    )
                    return grid
            if not rotated and "eng" in env["packs"]:
                cleaned, size, pixels = remove_grid(image)
                words = tess(cleaned, "eng", size, poll)
                signal = signal or bool(
                    re.search(
                        r"h\s*ospita|h[oô]pit|sanitaire|health",
                        phrase(words),
                        re.IGNORECASE,
                    )
                )
                if not grid_checked and signal:
                    specialized = grid_retry(path, p, image, words, poll, report)
                    if specialized:
                        for prior in rows:
                            report(
                                {
                                    "event": "superseded",
                                    "page": p,
                                    "raw": prior["raw"],
                                    "box": prior["cell_box"],
                                    "reason": "paired count and bed columns",
                                }
                            )
                        return specialized
                repair.extend(narrative(lines(words), p, "ocr-statement"))
                repair.extend(partition(words, p))
                repair = merge_bands(
                    repair, hierarchy(lines(words), p, "ocr-repair")[0], report
                )
                repair.extend(strip(words, p, size, pixels, local.directory, poll))
                if (
                    "there were" in phrase(words).lower()
                    or "there are" in phrase(words).lower()
                ):
                    repair.extend(prose(tess(image, "eng", size, poll), p))
                if not repair and signal:
                    secondary, _ = interpret(words, p, "ocr-repair")
                    for r in secondary:
                        if r.get("date_context"):
                            repair.append(r)
                report({"event": "grid_and_prose", "page": p, "records": len(repair)})
            if repair:
                # Keep all primary readings as evidence; use the structure
                # read for overlapping cells, including disagreements.
                from .hospital_fusion import same_cell

                for r in repair:
                    prior = [a for a in rows if same_cell(a, r)]
                    r["prior_readings"] = prior
                    if any(a["raw"] != r["raw"] for a in prior):
                        r["quarantine"] = "conflicting readings"
                    rows = [a for a in rows if a not in prior]
                return rows + repair
            reason = (
                "rotation"
                if rotated
                else "unresolved hospital table"
                if signal
                and (
                    rows
                    or any(e.get("hospital_terms") for e in events)
                    or (
                        "eng" in env["packs"]
                        and re.search(
                            r"hosp|hopit|kranken|مستشف|病院", terms(phrase(words))
                        )
                        and sum(any(c.isdecimal() for c in w.text) for w in words) >= 3
                    )
                )
                else ""
            )
            if reason and allowed and calls < limits["max_model_pages"]:
                calls += 1
                report({"event": "routing", "reason": reason, "page": p})
                try:
                    extra = infer(
                        local,
                        path,
                        p,
                        env["packs"],
                        poll,
                        report,
                        prepared=(rotated, script),
                    )
                except (OSError, ValueError, ProviderError) as exc:
                    poll()
                    local.stop()
                    allowed = False
                    report(
                        {"event": "model_unavailable", "reason": str(exc), "page": p}
                    )
                    if rows:
                        return rows
                    raise
                for r in extra:
                    r["models"] = local.info
                rows = list(reconcile(rows + extra))
                totals(rows)
                context_years(rows, image, p, path, local, env["packs"], poll, report)
            else:
                report(
                    {
                        "event": "skip_model",
                        "page": p,
                        "reason": "no signal"
                        if not reason
                        else "unavailable or budget",
                    }
                )
            return rows

        previous = None
        prior_band = None
        national = {}
        last = 0
        for i in range(0, len(selected), 16):
            batch = selected[i : i + 16]
            cursor = (
                iter(inventory(path, batch[0], batch[-1], False))
                if batch[-1] - batch[0] < 16
                else None
            )
            for p in batch:
                poll()
                if p != last + 1:
                    previous = None
                last = p
                if cursor is None:
                    _, rotation, words, scan = next(inventory(path, p, p, False))
                else:
                    page, rotation, words, scan = next(cursor)
                    while page < p:
                        page, rotation, words, scan = next(cursor)
                rows = []
                inherited, prior_band = prior_band, None
                if words:
                    turns = (
                        rotation // 90
                        if rotation % 180
                        and sum(w.h > w.w for w in words) > 0.45 * len(words)
                        else 0
                    )
                    rows, previous = interpret(
                        words,
                        p,
                        "pdf-image-text-layer" if scan else "pdf-native",
                        turns,
                        previous,
                    )
                    if not rows:
                        rows = list(prose(words, p, "pdf-narrative"))
                    if not turns:
                        rows = supplement(words, p, "pdf-structure", rows, emit)
                        bands, prior_band = hierarchy(
                            lines(words), p, "pdf-structure", inherited
                        )
                        rows = merge_bands(rows, bands, emit)
                if not words or (
                    scan
                    and not rows
                    and (
                        len(words) < 32
                        or re.search(
                            r"hosp|مستشف|病院|kranken", phrase(words), re.IGNORECASE
                        )
                    )
                ):
                    previous = None
                    try:
                        rows = checkpoint(
                            cache,
                            digest(
                                [key, p, allowed and calls < limits["max_model_pages"]]
                            ),
                            limits["max_mb"] * 1048576,
                            lambda p=p, partial=bool(words): raster(p, partial),
                            emit,
                            poll,
                        )
                    except (OSError, ProviderError, ValueError, sqlite3.Error) as exc:
                        poll()
                        emit({"event": "fallback", "page": p, "reason": str(exc)})
                        if isinstance(exc, sqlite3.Error) or (
                            isinstance(exc, OSError) and exc.errno == 28
                        ):
                            cache = None
                            rows = raster(p, bool(words))
                        else:
                            rows = list(
                                discover(
                                    path,
                                    [p],
                                    "auto",
                                    "vision",
                                    poll,
                                    emit,
                                    adaptive_language=True,
                                )
                            )
                if words and rows:
                    group_hints(words, rows)
                for (page, bounds), candidate in matches.items():
                    if p == page and not any(
                        tuple(r["cell_box"]) == bounds for r in rows
                    ):
                        rows.append(
                            dict(
                                candidate,
                                method="pdf-template",
                                ai=False,
                                row=round(bounds[1]),
                                column=round(bounds[0]),
                                table=f"{p}.template",
                                area="",
                                unit="hospitals",
                                scope="national",
                                rule="verified year strip",
                                ownership=[],
                                observed_year=int(candidate["raw_year"]),
                                detected_calendar="gregorian",
                                warnings=["Review template-only cell"],
                            )
                        )
                rows = list(validated_rows(rows, national, emit))
                emit(
                    {
                        "event": "page",
                        "page": p,
                        "records": len(rows),
                        "native": bool(words),
                    }
                )
                for r in rows:
                    hit = matches.pop((p, tuple(r["cell_box"])), None)
                    if hit:
                        r["template_match"] = hit
                        r["scope"] = hit["boundary"]
                        if hit["raw"] != r["raw"] or hit["raw_year"] != r["raw_year"]:
                            r["quarantine"] = "template disagreement"
                    elif scoped:
                        r["quarantine"] = "outside verified template scope"
                    r.update(
                        box_space="display top-left, 10000 units per axis",
                        engine_version=version(
                            shutil.which(
                                "pdftotext"
                                if r["method"].startswith("pdf")
                                else "tesseract"
                            )
                        ),
                    )
                    yield annotate(r)
        if matches:
            emit({"event": "unmatched_template_cells", "cells": list(matches.values())})
