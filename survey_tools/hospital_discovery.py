"""Bounded offline PDF inventory and table localization in display coordinates."""

import html
import itertools
import re
import shutil
import subprocess
import tempfile
from collections import Counter
from pathlib import Path

from .hospital_semantics import HOSP, Word, interpret, lines, number, phrase, terms
from .ocr_automation import choose, environment, retry
from .ocr_engine import pdf_length, run_tesseract

TOKEN = re.compile(
    r'<word xMin="([-\d.]+)" yMin="([-\d.]+)" xMax="([-\d.]+)" yMax="([-\d.]+)">(.*?)</word>',
    re.DOTALL,
)


def query(cmd):
    return subprocess.run(
        cmd,
        check=True,
        timeout=90,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
    ).stdout


def inventory(path, start, end, ocr_only=False):
    limits = ["-f", str(start), "-l", str(end)]
    info = query(["pdfinfo", "-box", *limits, str(path)])
    rotations = {
        int(n): int(r) % 360
        for n, r in re.findall(r"Page\s+(\d+) rot:\s+(-?\d+)", info)
    }
    if len(rotations) != end - start + 1:
        raise ValueError("Incomplete page geometry")
    images = {}
    if not ocr_only and shutil.which("pdfimages"):
        for line in query(["pdfimages", "-list", *limits, str(path)]).splitlines():
            cells = line.split()
            if len(cells) >= 14 and cells[2] == "image" and cells[0].isdecimal():
                try:
                    page = int(cells[0])
                    area = (
                        int(cells[3])
                        * int(cells[4])
                        * 72**2
                        / (float(cells[-4]) * float(cells[-3]))
                    )
                    images[page] = max(images.get(page, 0), area)
                except (ValueError, ZeroDivisionError):
                    continue
    if ocr_only:
        for p in range(start, end + 1):
            yield p, rotations[p], [], False
        return
    text = query(["pdftotext", "-bbox", *limits, str(path), "-"])
    chunks = re.findall(
        r'<page width="([\d.]+)" height="([\d.]+)">(.*?)</page>', text, re.DOTALL
    )
    if len(chunks) != end - start + 1:
        raise ValueError("Incomplete PDF text inventory")
    for p, (w, h, body) in enumerate(chunks, start):
        width, height = float(w), float(h)
        if rotations[p] % 180:
            width, height = height, width
        if min(width, height) <= 0:
            raise ValueError("Invalid PDF media box")
        words = []
        for x, y, a, b, t in TOKEN.findall(body):
            x, y, a, b = map(float, (x, y, a, b))
            if x < a and y < b and t.strip():
                words.append(
                    Word(
                        html.unescape(t),
                        x * 10000 / width,
                        y * 10000 / height,
                        (a - x) * 10000 / width,
                        (b - y) * 10000 / height,
                    )
                )
        yield (
            p,
            rotations[p],
            words,
            images.get(p, 0) > (0.22 if len(words) < 32 else 0.7) * width * height,
        )


def classify(words):
    rows = lines(words)
    text = terms(phrase(words))
    years = len(re.findall(r"\b(?:19|20|14)\d\d\b", text))
    numeric = sum(sum(number(w) for w in row) >= 2 for row in rows)
    headings = sum(bool(HOSP.search(terms(w.text))) for w in words)
    charts = bool(re.search(r"\b(?:figure|chart|graphique|grafico)\s*\d|شكل", text))
    kind = (
        "table"
        if numeric >= 2 or (years >= 2 and numeric)
        else "chart"
        if charts
        else "prose"
    )
    panels = (
        sum(
            any(b.x - a.x - a.w > 1200 for a, b in itertools.pairwise(row))
            for row in rows
        )
        >= 3
    )
    return {
        "kind": kind,
        "panels": panels,
        "chart_signal": charts,
        "hospital_terms": headings,
    }


def image_words(path, p, lang, dpi, check, emit, turns=0):
    with tempfile.TemporaryDirectory() as d:
        img = Path(d) / "page.pgm"
        cmd = [
            "pdftoppm",
            "-gray",
            "-singlefile",
            "-scale-to",
            str(int(dpi * 8.27)),
            "-f",
            str(p),
            "-l",
            str(p),
            str(path),
            str(img.with_suffix("")),
        ]
        retry(lambda: query(cmd), check, emit)
        magic, size, depth, data = img.read_bytes().split(b"\n", 3)
        width, height = map(int, size.split())
        if (
            magic != b"P5"
            or depth != b"255"
            or min(width, height) <= 0
            or width * height != len(data)
        ):
            raise ValueError("Invalid PDF raster")
        if turns:
            for _ in range(turns):
                data = b"".join(data[col::width] for col in range(width - 1, -1, -1))
                width, height = height, width
            img.write_bytes(f"P5\n{width} {height}\n255\n".encode() + data)
        _, words, _ = retry(lambda: run_tesseract(img, lang, 6, dpi), check, emit)
        return [
            Word(
                w.text,
                w.bbox.x * 10000 / width,
                w.bbox.y * 10000 / height,
                w.bbox.width * 10000 / width,
                w.bbox.height * 10000 / height,
                w.confidence,
            )
            for w in words
        ]


def discover(
    path, pages, language, mode, check, diagnostic=None, *, adaptive_language=False
):
    """discover: native plus real fallback. geometry: no raster OCR. vision: pixels only."""

    def emit(event, **details):
        if diagnostic:
            diagnostic({"event": event, "page": page, **details})

    page = None
    count = retry(lambda: pdf_length(path), check, emit)
    if pages is None and count > 5000:
        raise ValueError("Split discovery into batches of up to 5000 pages")
    selected = set(range(1, count + 1)) if pages is None else set(pages)
    if not selected or any(type(n) != int or not 1 <= n <= count for n in selected):
        raise ValueError("Invalid PDF pages")
    if len(selected) > 5000:
        raise ValueError("Split discovery into batches of up to 5000 pages")
    carry = None
    last = 0
    env = None
    kinds = Counter()
    for start in range(min(selected), max(selected) + 1, 16):
        end = min(start + 15, max(selected))
        batch = sorted(selected.intersection(range(start, end + 1)))
        if not batch:
            continue
        window = retry(
            lambda batch=batch: list(
                inventory(path, batch[0], batch[-1], mode == "vision")
            ),
            check,
            emit,
        )
        for page, rotation, words, scan in window:
            if page not in selected:
                continue
            check()
            if page != last + 1:
                carry = None
            last = page
            kind = (
                "pixels"
                if mode == "vision"
                else "image-text-layer"
                if scan and words
                else "text-layer"
                if words and not shutil.which("pdfimages")
                else "native"
                if words
                else "no-text"
            )
            kinds[kind] += 1
            turns = (
                rotation // 90
                if rotation % 180
                and words
                and sum(w.h > w.w for w in words) > len(words) * 0.45
                else 0
            )
            method = "pdf-" + kind
            meta = classify(words)
            records = []
            if meta["hospital_terms"] or carry:
                records, carry = interpret(words, page, method, turns, carry)
            if mode != "geometry" and (
                mode == "vision"
                or not words
                or (scan and not records and meta["hospital_terms"])
            ):
                if env is None:
                    env = retry(environment, check, emit)
                packs = env["packs"]
                try:
                    lang = choose(language, phrase(words), packs, path, page, emit)
                except ValueError as exc:
                    if not (
                        adaptive_language
                        and language == "auto"
                        and str(exc).startswith("Missing OCR language packs:")
                    ):
                        raise
                    lang = "+".join(k for k in ("eng", "ara", "fra") if k in packs)
                    if not lang:
                        raise
                    emit("script_fallback", language=lang, reason=str(exc))
                dpi = 300 if mode == "vision" or pages is not None else 150
                image = image_words(path, page, lang, dpi, check, emit)
                correction = 0
                if rotation % 180 and not classify(image)["hospital_terms"]:
                    correction = rotation // 90
                    image = image_words(path, page, lang, dpi, check, emit, correction)
                meta = classify(image)
                if adaptive_language and dpi < 300 and lang == "eng":
                    hint = terms(phrase(image))
                    if "fra" in packs and re.search(
                        r"etablissements|hospitaliers|ministere|sante|hopitaux|publique",
                        hint,
                    ):
                        lang = "fra"
                        emit("language_hint", language=lang)
                    if "por" in packs and re.search(r"hospitais|saude", hint):
                        lang = "por"
                        emit("language_hint", language=lang)
                if dpi < 300 and meta["hospital_terms"]:
                    image = image_words(path, page, lang, 300, check, emit, correction)
                    meta = classify(image)
                for _ in range((-correction) % 4):
                    image = [w.turn() for w in image]
                records, carry = interpret(
                    image, page, "ocr-discovery", correction, carry
                )
                for record in records:
                    record["ocr"] = {
                        "engine": "tesseract",
                        "language": lang,
                        "confidence": record["confidence"],
                        "bbox": record["cell_box"],
                    }
            emit("page", source=kind, rotation=rotation, records=len(records), **meta)
            for record in records:
                record["page_type"] = kind
                record["box_space"] = "display top-left, 10000 units per axis"
                yield record
    emit(
        "document",
        inventory=dict(kinds),
        classification="mixed" if len(kinds) > 1 else next(iter(kinds)),
    )
