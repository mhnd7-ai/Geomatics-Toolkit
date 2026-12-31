"""Local hospital evidence. No extraction method can update the official ledger."""

import re
import unicodedata
from datetime import datetime, timezone
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

from .coverage_matrix import NAMES
from .hospital_inputs import documents, fingerprint, pdf, read

HOSPITAL = re.compile(
    r"\bhospitals?\b|\bhospita(?:is|les)\b|h[oô]pita(?:l|ux)|ospedal[ei]|krankenh[aä]us|مستشف|بیمارستان|病院|医院|병원|больниц|अस्पताल|হাসপাতাল|โรงพยาบาล|rumah sakit|bệnh viện|hastane|hospitali",
    re.IGNORECASE,
)
EXCLUDE = re.compile(
    r"\b(?:beds?|clinics?|dispensaries|rate|density|lits?|camas?|leitos?|admissions?|centres?|centers?|staff|icu|patients?|doctors?|per|id|license|name|code|address)\b|أسرة|اسرة|أسرّة|عياد|سرير|أطباء|مركز|مراكز|病床|ベッド|%",
    re.IGNORECASE,
)
CATEGORIES = {
    "government": r"public|government|حكوم|públic|دولتی|公立",
    "private": r"priv|خاص|أهلي|اهلي|خصوصی|民营",
    "university": r"univers|جامع|大学",
    "military": r"milit|عسكري",
    "specialized": r"special|spécial|تخصص",
    "charitable": r"charit|خيري",
    "faith_based": r"faith|confessionnel",
}
YEAR = r"(?<!\d)(?:1[34]\d\d|19\d\d|20\d\d|25\d\d)(?!\d)"
AREA = re.compile(
    r"^\s*(?:area|region|province|district|city|country|state|governorate|administrative area|ref area|iso3|المحافظات|المحافظة|محافظة|المدينة|المنطقة|الدولة|地区|ولاية|estado|région)s?\s*$",
    re.IGNORECASE,
)
DATE = re.compile(
    r"^(year|time period|period|observation year|السنة|العام|سنة|année|ano|año|年)$",
    re.IGNORECASE,
)


def clean(value):
    s = unicodedata.normalize("NFKC", str(value)).replace("ـ", "")
    return "".join(
        str(unicodedata.decimal(c))
        if c.isdecimal()
        else str(ord(c) - 0xF030)
        if 0xF030 <= ord(c) <= 0xF039
        else c
        for c in s
        if unicodedata.category(c) != "Cf"
    ).strip()


def integer(value, decimal="."):
    if isinstance(value, bool) or value is None or decimal not in (".", ","):
        raise ValueError("Invalid count")
    s = clean(value)
    sep = "," if decimal == "." else "."
    s = s.replace("٬", sep).replace("٫", decimal)
    if (
        not re.fullmatch(
            r"(?:\d+|\d{1,3}(?P<sep>["
            + sep
            + r" ])\d{3}(?:(?P=sep)\d{3})*)(?:"
            + re.escape(decimal)
            + r"0+)?",
            s,
        )
        or len(s) > 30
    ):
        raise ValueError("Unknown or nonintegral hospital count")
    return int(Decimal(s.replace(sep, "").replace(" ", "").replace(decimal, ".")))


def period(value, calendar):
    raw = clean(value)
    if not re.fullmatch(YEAR, raw):
        return None
    n = int(raw)
    if calendar == "buddhist" and 2443 <= n <= 2642:
        return n - 543
    if calendar == "gregorian" and 1900 <= n <= 2099:
        return n
    return None


@lru_cache(maxsize=128)
def category(text):
    labels = [
        label
        for label, pattern in CATEGORIES.items()
        if re.search(pattern, text, re.IGNORECASE)
    ]
    return "+".join(labels) or "unspecified"


def table_cells(path, kind, check, model):
    headers = {}
    for table, n, record in read(path, kind, check):
        check()
        if not record:
            continue
        if isinstance(record, dict):
            cells = list(record.values())
            labels = list(record)
        else:
            cells = record
            if (
                (table not in headers or record == headers[table])
                and any(
                    HOSPITAL.search(clean(v))
                    or DATE.fullmatch(clean(v))
                    or AREA.fullmatch(clean(v))
                    for v in cells
                )
                and not any(
                    clean(v).isdecimal() and not re.fullmatch(YEAR, clean(v))
                    for v in cells
                )
            ):
                headers[table] = cells
                continue
            labels = headers.get(table, [])
        if labels and len(cells) != len(labels):
            raise ValueError("Irregular table width")
        fields = [clean(x).replace("_", " ") for x in labels]

        def field(pattern, cells=cells, fields=fields):
            found = [
                cells[i]
                for i, label in enumerate(fields)
                if i < len(cells) and pattern.fullmatch(label)
            ]
            return clean(found[0]) if len(found) == 1 and found[0] is not None else ""

        area = field(AREA)
        country = field(re.compile("iso3", re.IGNORECASE)) or (
            field(re.compile("ref area", re.IGNORECASE))
            if field(re.compile("ref area", re.IGNORECASE)).upper() in NAMES
            else ""
        )
        year = field(DATE)
        measure = field(
            re.compile("indicator|measure|category|type|المؤشر|الفئة", re.IGNORECASE)
        )
        for j, (label, v) in enumerate(zip(fields, cells), 1):
            inferred = False
            if (
                label.lower() in ("value", "obs value", "count", "عدد", "القيمة")
                and measure
            ):
                label = measure
            if re.fullmatch(YEAR, label) and cells and HOSPITAL.search(clean(cells[0])):
                label, observed = clean(cells[0]), label
            else:
                observed = year
            if EXCLUDE.search(label):
                continue
            if not HOSPITAL.search(label):
                if model is None or not label:
                    continue
                prediction = model.predict(label)
                if not prediction or prediction["suggestion"] != "hospital":
                    continue
                inferred = True
            yield {
                "country_hint": country,
                "page": None,
                "table": table,
                "row": n,
                "column": j,
                "header": label,
                "area": area,
                "raw_year": observed,
                "raw": v,
                "method": kind,
                "ai": inferred,
            }


def text_cells(page, method, text, check, column=None, width=None):
    table = ""
    heading = ""
    years = []
    col = None
    lines = [clean(l) for l in text.splitlines()]
    if method.startswith("ocr"):
        lines = [
            re.sub(r"\bH ospital", "Hospital", l, flags=re.IGNORECASE) for l in lines
        ]
    title = " ".join(lines[:5])
    dates = set(re.findall(YEAR, title))
    year = next(iter(dates)) if len(dates) == 1 else ""
    sector = category(title)
    for n, line in enumerate(lines, 1):
        check()
        if not line:
            continue
        if re.match(r"^(?:source|fonte|مصدر)\b", line, re.IGNORECASE):
            col = None
            years = []
            continue
        if re.match(
            r"^(?:con\. )?(?:table(?:au)?|tabela|جدول|cuadro)\b", line, re.IGNORECASE
        ):
            table = line[:200]
            years = []
            col = None
            heading = ""
            continue
        fields = re.split(r"\s{2,}|\t", line)
        timeline = re.findall(YEAR, line)
        if (
            len(timeline) >= 2
            and re.search(YEAR + r"\s+" + YEAR, line)
            and not HOSPITAL.search(line)
        ):
            years = timeline
            col = None
            continue
        numbers = list(re.finditer(r"(?<!\S)\d+(?:[.,٬٫]\d+)*(?!\S)", line))
        if (
            years
            and HOSPITAL.search(line)
            and not EXCLUDE.search(line)
            and len(numbers) == len(years)
        ):
            for j, (y, v) in enumerate(zip(years, numbers), 1):
                yield {
                    "page": page,
                    "table": table or page,
                    "row": n,
                    "column": j + 1,
                    "header": line[: numbers[0].start()].strip(),
                    "area": "",
                    "raw_year": y,
                    "raw": v[0],
                    "method": method,
                    "ai": False,
                }
            continue
        if (
            not numbers
            and not re.match(r"^[=.:]", line)
            and HOSPITAL.search(line)
            and len(line.split()) < 30
            and not line.endswith(".")
        ):
            options = [
                i
                for i, x in enumerate(fields)
                if HOSPITAL.search(x) and not EXCLUDE.search(x)
            ]
            if len(options) == 1:
                idx = options[0]
                heading = fields[idx] + " " + sector
                col = (
                    -1
                    if idx == len(fields) - 1
                    or AREA.fullmatch(fields[-1])
                    and idx == len(fields) - 2
                    else idx - 1
                    if idx > 0
                    else 0
                )
            continue
        if column is not None:
            if len(numbers) != width:
                continue
            col = column
            heading = "Hospital (explicit numeric field) " + sector
        if col is None or not numbers or len(numbers) < 1 or len(numbers) > 16:
            continue
        if not -len(numbers) <= col < len(numbers):
            continue
        area = line[: numbers[0].start()].strip() or line[numbers[-1].end() :].strip()
        if (
            not any(c.isalpha() for c in area)
            or len(area) > 95
            or len(line.split()) > 26
            or re.search(r"\d", area)
        ):
            continue
        yield {
            "page": page,
            "table": table or page,
            "row": n,
            "column": (col % len(numbers)) + 2,
            "header": heading,
            "area": area,
            "raw_year": year,
            "raw": numbers[col][0],
            "method": method,
            "ai": False,
        }


def extract_file(
    path,
    *,
    iso3,
    source,
    year=None,
    calendar="gregorian",
    decimal=".",
    pages=None,
    ocr="auto",
    language="eng",
    kind=None,
    column=None,
    width=None,
    check=lambda: None,
    model=None,
):

    if (
        decimal not in (".", ",")
        or iso3 not in NAMES
        or not source.strip()
        or calendar not in {"gregorian", "buddhist", "hijri", "solar_hijri"}
        or ocr not in {"auto", "always", "never", "enhanced"}
    ):
        raise ValueError("Invalid evidence settings")
    if (column is None) != (width is None):
        raise ValueError("Provide field and width together")
    if column is not None and (
        type(column) != int
        or type(width) != int
        or not 1 <= width <= 16
        or not -width <= column < width
    ):
        raise ValueError("Invalid PDF field")
    if re.search(
        r"(?:https?://[^/]*@|[?&](?:token|key|signature|password|api_key)=)",
        source,
        re.IGNORECASE,
    ):
        raise ValueError("Use a public source citation")
    path = Path(path).absolute()
    digest = fingerprint(path, check)
    stamp = datetime.now(timezone.utc).isoformat()
    for local, member in documents(path, check):
        sha = digest if local == path else fingerprint(local, check)
        fmt = kind or local.suffix.lower()[1:]
        if fmt == "pdf":
            with local.open("rb") as stream:
                if stream.read(5) != b"%PDF-":
                    raise ValueError("Invalid PDF signature")
        
# For enhanced OCR mode, pre-extract all candidates once
        enhanced_candidates_by_page = {}
        pdf_ocr_mode = ocr
        if ocr == "enhanced" and fmt == "pdf":
            try:
                from .ocr_engine import OCREngine
                context = {
                    "iso3": iso3,
                    "source_url": source,
                    "sha256": sha,
                    "year": year,
                    "calendar": calendar,
                    "decimal": decimal,
                }
                ocr_engine = OCREngine(languages=language)
                ocr_engine.set_check_function(check)
                candidates = ocr_engine.extract_candidates(local, context, pages=pages, ocr_mode="always")
                for cand in candidates:
                    enhanced_candidates_by_page.setdefault(cand.page_number, []).append(cand)
            except (KeyboardInterrupt, InterruptedError):
                raise
            except Exception as e:
                import sys
                print(f"Enhanced OCR extraction failed: {e}", file=sys.stderr)
            # Prevent duplicate processing in pdf() - we already extracted candidates
            pdf_ocr_mode = "enhanced_precomputed"
        
        # Handle both legacy and new OCR engine outputs
        pdf_stream = pdf(local, check, pages, pdf_ocr_mode, language)
        
        def _cells_from_pdf():
            for item in pdf_stream:
                check()
                # New OCR engine yields: (page, engine, lines, words, tables)
                # Legacy yields: (page, method, text)
                if len(item) == 5:
                    page, engine, lines, words, tables = item
                    # For enhanced mode, use pre-computed candidates
                    if ocr == "enhanced" and page in enhanced_candidates_by_page:
                        for cand in enhanced_candidates_by_page[page]:
                            yield {
                                "page": cand.page_number,
                                "table": cand.table_number,
                                "row": cand.row_number,
                                "column": cand.column_number,
                                "header": cand.indicator_name,
                                "area": cand.administrative_area,
                                "raw_year": cand.observation_year,
                                "raw": cand.original_raw_text,
                                "method": engine,
                                "ai": False,
                            }
                    else:
                        # Fallback to legacy table reconstruction for non-enhanced or when enhanced fails
                        for table in tables:
                            for cell in table.cells:
                                if cell.header:
                                    continue
                                yield {
                                    "page": page,
                                    "table": table.table_id,
                                    "row": cell.row,
                                    "column": cell.col,
                                    "header": cell.text,
                                    "area": "",
                                    "raw_year": "",
                                    "raw": cell.text,
                                    "method": engine,
                                    "ai": False,
                                }
                else:
                    page, method, text = item
                    for cell in text_cells(page, method, text, check, column, width):
                        yield cell
        
        stream = _cells_from_pdf() if fmt == "pdf" else table_cells(local, fmt, check, model)
        for cell in stream:
            check()
            raw = cell["raw_year"]
            label = raw or (clean(year) if year else "")
            y = period(label, calendar)
            warnings = []
            hint = cell.get("country_hint", "").upper()
            if hint and hint != iso3:
                raise ValueError("Country conflict. Filter the source by ISO3 first.")
            if y is None:
                warnings.append("year unresolved")
            if fmt == "pdf" and column is not None:
                warnings.append("Numeric column supplied by reviewer")
            if raw and year and clean(year) != raw:
                warnings.append("year disagreement")
            try:
                v = integer(cell["raw"], decimal)
            except ValueError:
                v = None
                warnings.append("missing or invalid count")
            if cell["method"].startswith("ocr"):
                warnings.append("OCR needs independent review")
            if cell["ai"]:
                warnings.append("model suggestion only")
            yield dict(
                cell,
                iso3=iso3,
                source=source,
                member=member,
                sha256=sha,
                container_sha256=digest,
                extracted_utc=stamp,
                calendar=calendar,
                reference_year=label,
                year=y,
                year_basis="document" if raw else "provided" if year else "unknown",
                category=category(cell["header"]),
                value=v,
                review="required",
                warnings=warnings,
            )
        if local != path and fingerprint(local, check) != sha:
            raise ValueError("Input changed during extraction")
    if fingerprint(path, check) != digest:
        raise ValueError("Input changed during extraction")
