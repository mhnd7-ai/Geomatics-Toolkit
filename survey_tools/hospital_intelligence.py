"""Fuse local optional image evidence and retain every disputed reading."""

import re
import shutil

from .document_provider import (
    LocalModels,
    ProviderError,
    capabilities,
    orientation,
    run,
    version,
)
from .hospital_discovery import classify, discover
from .hospital_fusion import annotate, reconcile, totals
from .hospital_semantics import (
    HOSP,
    Word,
    box,
    indicator,
    interpret,
    lines,
    phrase,
    terms,
)
from .ocr_automation import environment
from .ocr_engine import parse_tsv, pdf_length


def mapped(text, conf, rect, width, height):
    l, t, r, b = rect
    return Word(
        text.strip(),
        l * 10000 / width,
        t * 10000 / height,
        (r - l) * 10000 / width,
        (b - t) * 10000 / height,
        conf,
    )


def tess(path, lang, size, check, dy=0, psm=6):
    data = run(
        [
            "tesseract",
            str(path),
            "stdout",
            "-l",
            lang,
            "--psm",
            str(psm),
            "--dpi",
            "400",
            "-c",
            "tessedit_create_tsv=1",
        ],
        check,
    )
    out = []
    for token in parse_tsv(data, path)[1]:
        b = token.bbox
        out.append(
            mapped(
                token.text,
                token.confidence / 100,
                (b.x, b.y + dy, b.x + b.width, b.y + b.height + dy),
                *size,
            )
        )
    return out


def back(words, turns):
    for _ in range((-turns) % 4):
        words = [w.turn() for w in words]
    return words


def reconstruct(words, hints):
    # Use an independent OCR strip only for headers, never fill numeric gaps.
    rows = lines(words)
    years = [
        r
        for r in lines(hints)
        if sum(bool(re.fullmatch("(?:19|20)\\d{2}", w.text)) for w in r) >= 3
    ]
    for row in rows:
        dates = [w for w in row if re.fullmatch("(?:19|20)\\d{2}", w.text)]
        if len(dates) >= 2:
            better = [
                r
                for r in years
                if abs(r[0].cy - row[0].cy) < row[0].h and len(r) > len(dates)
            ]
            if better:
                row[:] = [
                    w for w in better[0] if re.fullmatch("(?:19|20)\\d{2}", w.text)
                ]
    return [w for row in rows for w in row]


def support(record, panel, size, turns):
    x, y, r, b = record["cell_box"]
    w = Word("", x, y, r - x, b - y)
    for _ in range(turns):
        w = w.turn()
    hits = []
    for row, col, rs, cs, head, rect in panel["cells"]:
        a = mapped("", None, rect, *size)
        if (
            a.x <= w.cx <= a.x + a.w
            and a.y <= w.cy <= a.y + a.h
            and a.w < 7000
            and a.h < 3000
        ):
            hits.append((a.w * a.h, row, col, rs, cs, head, box([a], turns)))
    if hits:
        _, row, col, rs, cs, head, bounds = min(hits)
        record["structure"] = {
            "row": row,
            "column": col,
            "rowspan": rs,
            "colspan": cs,
            "header": head,
            "box": bounds,
            "header_rows": sorted(
                {
                    i
                    for i, j, h, k, is_header, _ in panel["cells"]
                    if is_header and j <= col < j + k and i < row
                }
            ),
        }


def infer(session, path, page, packs, check, emit, *, prepared=None):
    image = session.directory / "page.pgm"
    if prepared is None:
        run(
            [
                "pdftoppm",
                "-singlefile",
                "-gray",
                "-f",
                str(page),
                "-l",
                str(page),
                "-scale-to",
                "3308",
                str(path),
                str(image.with_suffix("")),
            ],
            check,
        )
        turns, script = orientation(image, packs, check)
    else:
        turns, script = prepared
    reply = session.infer(turns)
    size = reply["size"]
    clean = session.directory / "clean.png"
    english = tess(clean, "eng", size, check) if "eng" in packs else []
    captions = []
    if "ara" in packs and script == "Arabic":
        for j, offset in enumerate(reply["bands"]):
            captions.extend(
                tess(session.directory / f"band{j}.png", "ara", size, check, offset, 11)
            )
    results = []
    for n, panel in enumerate(reply["panels"]):
        left, right = panel["x"]

        def belongs(w, left=left, right=right):
            return left <= w.cx * size[0] / 10000 < right

        hints = list(filter(belongs, english))
        words = [mapped(t, c, r, *size) for t, c, r in panel["words"] if t.strip()]
        words = reconstruct(words, hints)
        caps = [w for w in captions if belongs(w)]
        corrections = {}
        if "السنة" in phrase(caps) and any(indicator(w.text) == "beds" for w in caps):
            from dataclasses import replace

            corrections = {
                w.text: "المستشفيات" for w in caps if terms(w.text) == "المستسفيات"
            }
            caps = [replace(w, text=corrections.get(w.text, w.text)) for w in caps]
        if any(HOSP.search(terms(w.text)) for w in caps):
            words = [
                w for w in words if all(abs(w.cy - a.cy) > a.h for a in caps)
            ] + caps
        for variant, tokens in [("ppocr", words), ("clean-tesseract", hints)]:
            if not tokens:
                continue
            records, _ = interpret(back(tokens, turns), page, "ocr-" + variant, turns)
            layout = classify(tokens)
            for r in records:
                r["layout"] = layout
                r["header_corrections"] = corrections
                r["panel"] = n
                r["ai"] = True
                r["table"] = f"{n}/" + r["table"]
                support(r, panel, size, turns)
                r["ocr"] = {
                    "engine": variant,
                    "confidence": r["confidence"],
                    "bbox": r["cell_box"],
                    "script": script,
                }
                results.append(r)
    emit(
        {
            "worker": session.info,
            "event": "models",
            "page": page,
            "rotation_ccw": turns * 90,
            "script": script,
            "cells": sum(len(p["cells"]) for p in reply["panels"]),
            "panels": len(reply["panels"]),
            "seconds": reply["seconds"],
            "records": len(results),
        }
    )
    return results


def intelligence(path, pages, mode, check, diagnostic):
    emit = diagnostic or (lambda event: None)
    packs = environment()["packs"]
    count = pdf_length(path)
    selected = sorted(set(pages if pages is not None else range(1, count + 1)))
    if (
        not selected
        or len(selected) > 5000
        or any(type(i) != int or not 1 <= i <= count for i in selected)
    ):
        raise ValueError("Invalid intelligent PDF page selection")
    models = capabilities()["worker"] and mode != "local_pixels"
    if not models:
        emit(
            {
                "event": "local",
                "reason": capabilities()["status"]
                if mode != "local_pixels"
                else "selected",
            }
        )
    with LocalModels(check) as session:
        fallback = ""

        def combine(rows, p):
            nonlocal models, fallback
            if models:
                try:
                    rows += infer(session, path, p, packs, check, emit)
                except (OSError, ProviderError, ValueError) as exc:
                    check()
                    models = False
                    fallback = str(exc)
                    session.stop()
                    emit({"event": "fallback", "reason": str(exc), "page": p})
            merged = list(reconcile(rows))
            totals(merged)
            for r in merged:
                r.update(
                    page_type="pixels",
                    box_space="display top-left, 10000 units per axis",
                    engine_version=version(shutil.which("tesseract")),
                )
                if any(
                    s["structure"] or s["method"] != "ocr-discovery"
                    for s in r["readings"]
                ):
                    r["models"] = session.info
                if fallback:
                    r["warnings"].append("Model fallback: " + fallback)
                if r["method"] == "ocr-ppocr":
                    r["engine_version"] = session.info["versions"][
                        "rapidocr-onnxruntime"
                    ]
                yield annotate(r)

        if mode != "intelligent":
            for p in selected:
                check()
                yield from combine(
                    list(
                        discover(
                            path,
                            [p],
                            "auto",
                            "vision",
                            check,
                            emit,
                            adaptive_language=True,
                        )
                    ),
                    p,
                )
            return
        # Stream native inventory once. Buffer only the current raster page.
        pending = []
        intensive = pages is not None or count <= 16

        def inventory(event):
            if (
                event["event"] == "page"
                and (
                    intensive
                    or (
                        event["hospital_terms"]
                        and not event["records"]
                        and event["kind"] == "table"
                    )
                )
                and (
                    event["source"] == "no-text"
                    or (
                        event["source"] == "image-text-layer"
                        and event["hospital_terms"]
                    )
                )
            ):
                pending.append(event["page"])
            emit(event)

        buffered = []
        for r in discover(
            path, pages, "auto", "discover", check, inventory, adaptive_language=True
        ):
            while pending and pending[0] < r["page"]:
                yield from combine(buffered, pending.pop(0))
                buffered = []
            if pending and pending[0] == r["page"] and r["method"].startswith("ocr"):
                buffered.append(r)
            else:
                if pending and pending[0] == r["page"]:
                    pending.pop(0)
                r["engine_version"] = version(
                    shutil.which(
                        "pdftotext" if r["method"].startswith("pdf") else "tesseract"
                    )
                )
                yield annotate(r)
        for p in pending:
            yield from combine(buffered, p)
            buffered = []
