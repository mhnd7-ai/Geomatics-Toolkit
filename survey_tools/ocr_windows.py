"""Offline second pass on reviewer-located numeric strips, no answer keys."""

import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from .ocr_automation import choose, environment, retry
from .ocr_engine import run_tesseract


def dimensions(path, page):
    if type(page) != int or page < 1:
        raise ValueError("Invalid page")
    info = subprocess.run(
        ["pdfinfo", "-f", str(page), "-l", str(page), "-box", str(path)],
        capture_output=True,
        timeout=20,
        check=True,
        text=True,
    ).stdout
    found = re.search(
        r"MediaBox:\s+([0-9.-]+)\s+([0-9.-]+)\s+([0-9.-]+)\s+([0-9.-]+)", info
    )
    rotation = re.search(r"rot:\s+(-?\d+)", info)
    if not found or not rotation or int(rotation[1]) % 90:
        raise ValueError("Need page rotation and media box")
    x, y, right, bottom = map(float, found.groups())
    w, h = right - x, bottom - y
    if min(w, h) <= 0:
        raise ValueError("Empty page")
    # pdftoppm crops in displayed coordinates, after PDF rotation.
    return (h, w) if int(rotation[1]) % 180 else (w, h)


def crop(path, page, window, shape, out, rotate_ccw=False):
    # Windows use ten-thousandths of the page. Render only the strip.
    x, y, right, bottom = window
    if not all(type(n) == int for n in window) or not (
        0 <= x < right <= 10000 and 0 <= y < bottom <= 10000
    ):
        raise ValueError("Invalid window")
    w, h = shape
    scale = min(
        10000 / max(w, h),
        80 * 10000 / (w * (right - x) if rotate_ccw else h * (bottom - y)),
    )
    width, height = round(w * scale), round(h * scale)
    left, top = int(width * x / 10000), int(height * y / 10000)
    dx, dy = round(width * (right - x) / 10000), round(height * (bottom - y) / 10000)
    if min(dx, dy) < 4 or dx * dy > 2000000:
        raise ValueError("Select a readable row")
    subprocess.run(
        [
            "pdftoppm",
            "-singlefile",
            "-f",
            str(page),
            "-l",
            str(page),
            "-scale-to",
            str(max(width, height)),
            "-x",
            str(left),
            "-y",
            str(top),
            "-W",
            str(dx),
            "-H",
            str(dy),
            "-gray",
            str(path),
            str(out.with_suffix("")),
        ],
        timeout=45,
        check=True,
        capture_output=True,
    )
    magic, size, depth, data = out.read_bytes().split(b"\n", 3)
    a, b = map(int, size.split())
    if (
        (magic, depth) != (b"P5", b"255")
        or len(data) != a * b
        or not (0 < a <= dx and 0 < b <= dy)
    ):
        raise ValueError("Invalid raster crop")
    if rotate_ccw:
        data = b"".join(data[col::a] for col in range(a - 1, -1, -1))
        a, b = b, a
    border = b"\xff" * 12
    margin = b"\xff" * ((a + 24) * 12)
    with out.open("wb") as stream:
        stream.write(f"P5\n{a + 24} {b + 24}\n255\n".encode())
        stream.write(margin)
        for pos in range(0, len(data), a):
            stream.write(border + data[pos : pos + a] + border)
        stream.write(margin)


def read_windows(
    path, page, windows, language="eng", check=lambda: None, *, rotate_ccw=False
):
    """Return raw readings in visual order. Caller must verify scope, headers and dates."""
    from .hospital_extract import integer

    if not 1 <= len(windows) <= 100:
        raise ValueError("Select 1–100 numeric strips")
    events = []

    def emit(event, **details):
        events.append({"event": event, **details})

    path = Path(path).resolve()
    shape = retry(lambda: dimensions(path, page), check, emit)
    packs = retry(environment, check, emit)["packs"]
    lang = choose(language, "", packs, path, page, emit)
    readings = []
    with TemporaryDirectory() as folder:
        image = Path(folder) / "strip.pgm"
        for window in windows:
            retry(
                lambda window=window: crop(
                    path, page, window, shape, image, rotate_ccw
                ),
                check,
                emit,
            )
            trials = []
            for psm in (7, 6, 8):
                _, words, _ = retry(
                    lambda psm=psm: run_tesseract(image, lang, psm), check, emit
                )
                values = []
                for word in sorted(words, key=lambda item: item.bbox.x):
                    if word.text in {"|", "│", "┃"}:
                        continue
                    try:
                        values.append(integer(word.text))
                    except ValueError:
                        values.append(None)
                confidence = min((w.confidence for w in words), default=0)
                trials.append(
                    {
                        "psm": psm,
                        "values": values,
                        "confidence": confidence,
                        "tokens": [w.text for w in words],
                    }
                )
                if confidence >= 0.85 and None not in values:
                    break
            best = max(
                trials,
                key=lambda t: (
                    bool(t["values"]) and None not in t["values"],
                    sum(p["values"] == t["values"] for p in trials),
                    t["confidence"],
                ),
            )
            readings.append(
                {
                    "window": window,
                    "trials": trials,
                    "values": best["values"],
                    "review": "required",
                    "disagreement": any(p["values"] != best["values"] for p in trials),
                }
            )
    return readings, events
