"""Opt-in local, page-granular candidate checkpoints. Never publish statistics."""

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from contextlib import ExitStack
from functools import lru_cache
from pathlib import Path

from . import ocr_engine as engine
from .hospital_extract import EXCLUDE, HOSPITAL, candidate_cells, integer, text_cells
from .recovery import acquire

VERSION = "candidate-1"
PREPROCESSING = "raw300-adaptive400-contrast100-v1"
LIMIT = 16 * 1024 * 1024


def encode(obj):
    return json.dumps(
        obj, allow_nan=False, sort_keys=True, separators=(",", ":")
    ).encode()


@lru_cache(maxsize=64)
def tool_digest(path, size, mtime, ctime):
    sha = hashlib.sha256()
    with Path(path).open("rb") as stream:
        while block := stream.read(1024 * 1024):
            sha.update(block)
    return sha.hexdigest()


def signature(path, strong=True):
    if not path:
        return None
    stat = Path(path).stat()
    identity = (str(path), stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns)
    return tool_digest(*identity) if strong else identity


def environment():
    """Include tool builds, trained data and font environment in cache identity."""
    tools = {
        name: signature(shutil.which(name))
        for name in ("pdftotext", "pdftoppm", "pdfinfo", "tesseract", "fc-match")
    }
    root = os.getenv("TESSDATA_PREFIX")
    if root:
        packs = {p.stem: signature(p) for p in Path(root).glob("*.traineddata")}
    elif tools["tesseract"]:
        info = subprocess.run(
            ["tesseract", "--list-langs"],
            capture_output=True,
            text=True,
            timeout=10,
            check=True,
        ).stdout.splitlines()
        folder = re.search('"([^"]+)"', info[0]) if info else None
        packs = {}
        for name in info[1:]:
            path = Path(folder[1]) / (name + ".traineddata") if folder else None
            packs[name] = signature(path) if path and path.is_file() else None
    else:
        packs = {}
    if tools["fc-match"]:
        fonts = subprocess.run(
            ["fc-match", "-s", "-f", "%{file}\\n", "Times New Roman"],
            check=False,
            capture_output=True,
            text=True,
            timeout=10,
        ).stdout.splitlines()
        tools["fonts"] = [signature(p, False) for p in fonts if Path(p).is_file()]
    return {
        "tools": tools,
        "packs": packs,
        "version": VERSION,
        "preprocessing": PREPROCESSING,
        "opencv": engine.cv2.__version__ if engine.CV2_AVAILABLE else None,
    }


def retry(action, check, emit):
    for attempt in range(3):
        check()
        try:
            return action()
        except (subprocess.SubprocessError, ValueError, OSError) as exc:
            if isinstance(exc, InterruptedError):
                raise
            if isinstance(exc, ValueError) and not str(exc).startswith(
                ("Enhanced OCR failed", "Tesseract failed")
            ):
                raise
            if isinstance(exc, (FileNotFoundError, PermissionError)) or attempt == 2:
                emit("failed", reason=type(exc).__name__)
                raise ValueError(
                    f"OCR dependency or processing failure: {exc}"
                ) from exc
            emit("retry", reason=type(exc).__name__, attempt=attempt + 1)
            for _ in range(2**attempt * 3):
                check()
                time.sleep(0.05)


def restore(path, key, page, context, emit):
    if not path.exists():
        return None
    try:
        if path.is_symlink() or path.stat().st_size > LIMIT:
            raise ValueError
        digest, raw = path.read_bytes().split(b"\n", 1)
        if hashlib.sha256(key.encode() + raw).hexdigest().encode() != digest:
            raise ValueError
        kind, rows = json.loads(raw)
        if kind not in ("native", "ocr") or not isinstance(rows, list) or not rows:
            raise ValueError
        out = []
        for row in rows:
            if kind == "native":
                if (
                    row["page"] != page
                    or row["method"] != "pdf-text"
                    or row["ai"] is not False
                ):
                    raise ValueError
                out.append(row)
            else:
                if row["bounding_box"]:
                    row["bounding_box"] = engine.BoundingBox(**row["bounding_box"])
                c = engine.ExtractionCandidate(**row)
                if (
                    c.page_number != page
                    or c.review_status != "required"
                    or c.document_sha256 != context["sha256"]
                    or c.iso3 != context["iso3"]
                ):
                    raise ValueError
                out.append(c)
        return kind, out
    except (ValueError, KeyError, TypeError, RecursionError, OSError):
        emit("corrupt")
        return None


def checkpoint(root, key, page, context, compute, check, emit):
    if root is None:
        return compute()
    if Path(root).is_symlink():
        raise ValueError("Linked OCR root")
    folder = Path(root) / key
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    if folder.is_symlink():
        raise ValueError("Linked OCR cache")
    deadline = time.monotonic() + 180
    while True:
        check()
        try:
            guard = acquire(folder)
            break
        except ValueError:
            if (
                time.monotonic() >= deadline
                or (folder / ".survey-session.lock").is_symlink()
            ):
                raise
            time.sleep(0.1)
    with guard:
        path = folder / "review.json"
        tmp = folder / "writing.tmp"
        tmp.unlink(missing_ok=True)
        hit = restore(path, key, page, context, emit)
        if hit:
            emit("hit", kind=hit[0])
            return hit
        kind, items = compute()
        check()
        if kind == "ocr" and any(row.layout.get("incomplete_passes") for row in items):
            emit("not_cached_incomplete")
        elif items:
            raw = encode(
                [kind, items if kind == "native" else [c.to_dict() for c in items]]
            )
            payload = (
                hashlib.sha256(key.encode() + raw).hexdigest().encode() + b"\n" + raw
            )
            if len(payload) <= LIMIT:
                try:
                    with tmp.open("xb") as out:
                        out.write(payload)
                        out.flush()
                        os.fsync(out.fileno())
                    check()
                    os.replace(tmp, path)
                    emit("saved", kind=kind)
                finally:
                    tmp.unlink(missing_ok=True)
            else:
                emit("over_cache_limit")
        return kind, items


def choose(language, text, packs, path, page, emit):
    if language != "auto":
        if not re.fullmatch(r"[a-zA-Z_]+(?:[+][a-zA-Z_]+)*", language):
            raise ValueError("Invalid OCR languages")
        wanted = list(dict.fromkeys(language.split("+")))
    elif sum(c.isalpha() for c in text) >= 12:
        wanted = [engine.detect_language(text)]
        if re.search(r"hôpit|hospita[l]iers|santé", text, re.IGNORECASE):
            wanted = ["fra"]
        elif re.search(r"hospitais|saúde", text, re.IGNORECASE):
            wanted = ["por"]
        if re.search("[ء-ي]", text) and "ara" not in wanted:
            wanted.append("ara")
        if wanted == ["ara"] and re.search("[a-zA-Z]{4}", text):
            wanted.append("eng")
    else:
        script = ""
        if "osd" in packs and len(packs.keys() - {"osd"}) > 1:
            with tempfile.TemporaryDirectory() as d:
                sample = Path(d) / "sample.png"
                engine.render_pdf_page(path, page, 150, sample)
                probe = subprocess.run(
                    ["tesseract", str(sample), "stdout", "--psm", "0", "-l", "osd"],
                    check=False,
                    timeout=20,
                    capture_output=True,
                    text=True,
                )
                match = re.search(r"Script: (\w+)", probe.stdout)
                if match:
                    script = match[1]
        hint = {
            "Arabic": "ara",
            "Cyrillic": "rus",
            "Devanagari": "hin",
            "Han": "chi_sim",
        }.get(script)
        wanted = [hint] if hint else [p for p in ("eng", "ara") if p in packs]
        if not hint and script == "Latin" and "eng" in packs:
            wanted = ["eng"]
        if not wanted and len(packs.keys() - {"osd"}) == 1:
            wanted = list(packs.keys() - {"osd"})
        if hint == "ara" and "eng" in packs:
            wanted.append("eng")
        emit("script", script=script or "uncertain")
    missing = set(wanted) - packs.keys()
    if missing or not wanted:
        emit("missing_pack", languages=sorted(missing))
        raise ValueError(
            "Missing OCR language packs: "
            + (", ".join(sorted(missing)) or "select installed LANG")
        )
    return "+".join(wanted)


def recognize(path, page, context, mode, language, env, count, check, emit):
    text = ""
    if mode == "smart" and env["tools"]["pdftotext"]:
        try:
            text = retry(
                lambda: (
                    subprocess.run(
                        [
                            "pdftotext",
                            "-layout",
                            "-f",
                            str(page),
                            "-l",
                            str(page),
                            str(path),
                            "-",
                        ],
                        timeout=30,
                        capture_output=True,
                        check=True,
                        text=True,
                    ).stdout
                ),
                check,
                emit,
            )
        except ValueError:
            emit("native_unavailable")
        rows = list(
            text_cells(
                page, "pdf-text", text, check, context["column"], context["width"]
            )
        )
        emit("native_probe", characters=len(text.strip()), rows=len(rows))
        if (
            len(rows) >= 2
            and context["column"] is not None
            and "\ufffd" not in text
            and HOSPITAL.search(text)
            and not EXCLUDE.search(text)
        ):
            try:
                counts = [integer(r["raw"], context["decimal"]) for r in rows]
            except ValueError:
                counts = []
            if (
                counts
                and all(v is not None and v >= 0 for v in counts)
                and len({r["area"] for r in rows if r["area"]}) == len(rows)
            ):
                return "native", rows
        emit("fallback_ocr", reason="insufficient native evidence")
    for tool in ("pdftoppm", "tesseract"):
        if not env["tools"][tool]:
            raise ValueError("Missing OCR dependency: " + tool)
    lang = choose(language, text, env["packs"], path, page, emit)
    emit("recognize", language=lang)
    reader = engine.OCREngine(languages=lang)
    reader.page_count = count
    degraded = []

    def degraded_event(event, **details):
        degraded.append(event)
        emit(event, **details)

    reader.report_event = degraded_event
    reader.set_check_function(check)
    items, _ = reader.collect(path, context, [page])
    low = sum(c.confidence_score < 0.7 for c in items)
    if low:
        emit("low_confidence", count=low)
    if degraded:
        for item in items:
            item.layout = dict(item.layout, incomplete_passes=True)
    return "ocr", items


def automated(path, check, pages, language, context, *, mode, cache_dir, diagnostic):
    def report(event, **details):
        if diagnostic:
            diagnostic(dict(event=event, page=page, **details))

    page = None
    count = retry(lambda: engine.pdf_length(path), check, report)
    selection = range(1, count + 1) if pages is None else tuple(pages)
    if (
        not selection
        or len(selection) > 500
        or any(type(p) != int or not 1 <= p <= count for p in selection)
    ):
        raise ValueError("Select up to 500 valid PDF pages")
    env = retry(environment, check, report)
    report("inspection", pages=len(set(selection)), mode=mode, version=VERSION)
    prefix = hashlib.sha256(encode([context, mode, language, env])).hexdigest()
    native, candidates, empty = [], [], []
    with ExitStack() as stack:
        snapshot = None
        for page in sorted(set(selection)):
            key = hashlib.sha256(encode([prefix, page])).hexdigest()

            def compute(page=page):
                nonlocal snapshot
                if cache_dir is not None and snapshot is None:
                    snapshot = (
                        Path(stack.enter_context(tempfile.TemporaryDirectory()))
                        / "document.pdf"
                    )
                    digest = hashlib.sha256()
                    with path.open("rb") as source, snapshot.open("xb") as dest:
                        while block := source.read(1024 * 1024):
                            check()
                            digest.update(block)
                            dest.write(block)
                    if digest.hexdigest() != context["sha256"]:
                        raise ValueError("Input changed before OCR")
                return retry(
                    lambda: recognize(
                        snapshot or path,
                        page,
                        context,
                        mode,
                        language,
                        env,
                        count,
                        check,
                        report,
                    ),
                    check,
                    report,
                )

            kind, items = checkpoint(
                cache_dir, key, page, context, compute, check, report
            )
            report("candidates", kind=kind, count=len(items))
            if not items:
                empty.append(str(page))
            (native if kind == "native" else candidates).extend(items)
    if candidates:
        native.extend(
            candidate_cells(engine.OCREngine.finalize(candidates, empty), check)
        )
    elif not native:
        raise ValueError("Enhanced OCR found no hospital candidates on selected pages")
    elif empty:
        native[0].setdefault("warnings", []).append(
            "No hospital candidates on pages: " + ", ".join(empty)
        )
    yield from sorted(native, key=lambda cell: cell["page"])
