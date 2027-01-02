"""Geometric hospital-table interpretation, independent of reference observations."""

import re
import unicodedata
from collections import defaultdict
from difflib import SequenceMatcher
from functools import lru_cache
from itertools import pairwise
from statistics import median

from .hospital_extract import EXCLUDE, HOSPITAL, clean

DIRECTION = {
    "north": "n",
    "south": "s",
    "east": "e",
    "west": "w",
    "nord": "n",
    "sud": "s",
    "شمال": "n",
    "جنوب": "s",
    "شرق": "e",
    "غرب": "w",
}
NUM = re.compile(r"(?:\d{1,3}(?:[,٬.]\d{3})+|\d+|[-–—])$")
YEAR = re.compile(r"(?:19|20)\d{2}$")
STOP = re.compile(r"^(?:note|source|fonte|ملاحظة|المصدر|\*)", re.IGNORECASE)


def key(s):
    s = unicodedata.normalize("NFKD", clean(s).casefold())
    return "".join(c for c in s if c.isalnum()).translate(str.maketrans("ىة", "يه"))


def directions(s):
    return {DIRECTION[t] for t in clean(s).casefold().split() if t in DIRECTION}


class Gazetteer:
    """Compare complete labels, rejecting direction changes and close runners-up."""

    def __init__(self, aliases):
        self.entries = defaultdict(set)
        for raw, area in aliases:
            self.entries[key(raw)].add(area)
            self.entries[key(area)].add(area)

    def resolve(self, *labels):
        matches = {}
        for label in labels:
            direction = directions(label)
            for raw in {label, " ".join(label.split()[::-1])}:
                k = key(raw)
                if not k:
                    continue
                names = self.entries.get(k)
                if names:
                    for name in names:
                        if not direction or direction == directions(name):
                            matches[name] = 1.0
                elif 6 <= len(k) <= 80:
                    for alias, names in self.entries.items():
                        if abs(len(alias) - len(k)) > 2:
                            continue
                        for name in names:
                            if direction != directions(name):
                                continue
                            score = SequenceMatcher(
                                None, k, alias, autojunk=False
                            ).ratio()
                            if score >= 0.85:
                                matches[name] = max(matches.get(name, 0), score)
        ranked = sorted(matches, key=matches.get, reverse=True)
        if (
            not ranked
            or len(ranked) > 1
            and matches[ranked[0]] - matches[ranked[1]] < 0.09
        ):
            return "", 0.0, sorted(ranked)
        return ranked[0], round(matches[ranked[0]], 3), []


@lru_cache(maxsize=1)
def egypt():
    from .ocr_engine import EGYPT_GOVERNORATES_AR_TO_EN

    return Gazetteer(EGYPT_GOVERNORATES_AR_TO_EN.items())


def x(w):
    return w.bbox.center[0]


def words(line):
    return sorted(line.words, key=x)


def timeline(lines):
    """Align cells to printed years, without shifting subsequent values across blanks."""
    years = []
    rows = []
    for n, line in enumerate(lines, 1):
        ws = words(line)
        dates = [w for w in ws if YEAR.fullmatch(clean(w.text))]
        if len(dates) >= 3 and len({w.text for w in dates}) == len(dates):
            years = dates
            continue
        if not years or STOP.match(clean(line.text)):
            years = []
            continue
        gap = min(x(b) - x(a) for a, b in pairwise(years))
        if gap <= 0:
            continue
        label = clean(" ".join(w.text for w in ws if x(w) < x(years[0]) - gap / 2))
        if not HOSPITAL.search(label) or EXCLUDE.search(label):
            continue
        for col, date in enumerate(years, 2):
            aligned = [w for w in ws if abs(x(w) - x(date)) < 0.46 * gap]
            if len(aligned) == 1:
                rows.append(
                    (
                        n,
                        col,
                        aligned[0],
                        label,
                        "",
                        clean(date.text),
                        {"scope": "series"},
                    )
                )
    return rows


def layout(result, iso):
    """Find a labeled hospital column, requiring repeated numeric alignment."""
    lines = result.lines
    series = timeline(lines)
    if series:
        return series
    header = []
    for line in lines:
        ws = words(line)
        if sum(
            bool(NUM.fullmatch(clean(w.text))) for w in ws
        ) >= 3 and not HOSPITAL.search(clean(line.text)):
            break
        header.append(line)
    text = clean(" ".join(l.text for l in header))
    if not re.search(r"region|governorate|province|district|محافظ", key(text)):
        return []
    years = set(re.findall(r"\b(?:19|20)\d{2}\b", text))
    year = years.pop() if len(years) == 1 else ""
    sector = (
        "private"
        if re.search("private|الخاص", text, re.IGNORECASE)
        else "government"
        if re.search("government|الحكوم", text, re.IGNORECASE)
        else ""
    )
    anchors = []
    beds = []
    for line in header:
        ws = words(line)
        if len(ws) > 12 and re.search("table|جدول", line.text, re.IGNORECASE):
            continue
        for j, w in enumerate(ws):
            term = clean(w.text)
            if EXCLUDE.fullmatch(term):
                beds.append(x(w))
            if (
                term.startswith(("مستشف", "المستشف"))
                or HOSPITAL.fullmatch(term)
                or any(
                    key("".join(t.text for t in ws[k : j + 1])) == "hospital"
                    for k in range(max(0, j - 3), j)
                )
            ):
                anchors.append(x(w))
    if not anchors:
        return []
    data = lines[len(header) :]
    points = [x(w) for l in data for w in l.words if NUM.fullmatch(clean(w.text))]
    if not points:
        return []
    tol = median(w.bbox.height for l in data for w in l.words) * 1.6
    if tol <= 0:
        return []
    # Require a column underneath the heading, not just a hospital mention in the title.
    centers = []
    for pos in sorted(points):
        if not centers or pos - centers[-1][0] > tol:
            centers.append([])
        centers[-1].append(pos)
    centers = [median(c) for c in centers if len(c) >= 3]
    if not centers:
        return []
    columns = set()
    for a in anchors:
        c = min(centers, key=lambda p: abs(p - a))
        if abs(c - a) <= tol * 2.5 and not any(abs(c - b) < tol for b in beds):
            columns.add(c)
    if len(columns) != 1:
        return []
    center = columns.pop()
    table_no = re.search(r"\btable\s+(?:no\.?\s*)?(\d+)\b", text, re.IGNORECASE)
    rows = []
    pending = ""
    for n, line in enumerate(data, len(header) + 1):
        if STOP.match(clean(line.text)):
            break
        ws = words(line)
        if re.search(
            "governorate|province|region|محافظ", key(line.text)
        ) and HOSPITAL.search(line.text):
            pending = ""
            continue
        nums = [w for w in ws if NUM.fullmatch(clean(w.text))]
        if not nums and ws and max(map(x, ws)) < centers[0] - tol:
            pending = clean(line.text)
            continue
        aligned = [w for w in ws if abs(x(w) - center) < tol]
        left = clean(" ".join(w.text for w in ws if x(w) < centers[0] - tol * 2))
        right = clean(" ".join(w.text for w in ws if x(w) > centers[-1] + tol * 2))
        left = (pending + " " + left).strip()
        pending = ""
        if len(nums) < 2 or not (left or right):
            continue
        if len(aligned) != 1:
            from .ocr_engine import BoundingBox, OCRWord

            # Represent an unresolved target explicitly, never shift a neighboring column.
            aligned = [
                OCRWord(
                    "", 0, BoundingBox(int(center), line.bbox.y, 0, line.bbox.height)
                )
            ]
        raw = left or right
        info = {"labels": [left, right], "scope": "region", "sector": sector}
        area = raw
        if not aligned[0].text:
            info["quarantine"] = "missing or split numeric cell"
        if table_no:
            info["table_number"] = table_no[1]
        if key(raw) in {"total", "grandtotal", "الاجمالي", "اجمالي"}:
            area = "Total"
            info["scope"] = "total"
        elif iso == "EGY":
            area, score, choices = egypt().resolve(left, right)
            if choices:
                neighbours = [w for w in nums if x(w) < center - tol]
                if neighbours and any(abs(x(neighbours[-1]) - b) < tol for b in beds):
                    info["adjacent_beds"] = clean(neighbours[-1].text)
            info.update(match_score=score, alternatives=choices)
            if not area:
                info["quarantine"] = "ambiguous or unknown geographic label"
                area = "Unresolved: " + raw
        elif iso == "TZA":
            area, score, choices = TZ.resolve(raw)
            if not area and not choices:
                # Same physical row across scales, independent segmentations must agree exactly.
                readings = []
                for dpi, psm, other in getattr(result, "other_passes", ()):
                    scale = result.dpi / dpi
                    nearby = [
                        l
                        for l in other
                        if abs(scale * l.bbox.center[1] - line.bbox.center[1]) < tol / 2
                    ]
                    if len(nearby) != 1:
                        continue
                    label = " ".join(
                        w.text
                        for w in words(nearby[0])
                        if scale * x(w) < centers[0] - tol * 2
                    )
                    resolved, confidence, _ = TZ.resolve(label)
                    if confidence == 1:
                        readings.append((f"{dpi}/{psm}", label, resolved))
                if len(readings) >= 2 and len({r[2] for r in readings}) == 1:
                    area = readings[0][2]
                    score = 1.0
                    info["corroboration"] = readings
            info.update(match_score=score, alternatives=choices)
            if not area:
                info["quarantine"] = "ambiguous or unknown geographic label"
                area = "Unresolved: " + raw
            elif area in TZ_SUBTOTALS:
                info["scope"] = "subtotal"
            elif area == "Tanzania":
                info["scope"] = "total"
        else:
            area = re.sub(r"\s+(?=[a-z])", "", raw)
            if key(raw).startswith("subtotal"):
                info["scope"] = "subtotal"
        rows.append(
            (
                n,
                centers.index(center) + 2,
                aligned[0],
                "Hospitals " + sector,
                area,
                year,
                info,
            )
        )
    return rows


def rank(rows):
    # No expected values or reference cell counts enter strategy selection.
    return (
        sum(bool(NUM.fullmatch(clean(r[2].text))) for r in rows),
        sum(r[6]["scope"] == "total" for r in rows),
        sum(r[2].confidence for r in rows),
    )


# Label vocabulary only, from NBS PHC Table 6. No observations or row order.
TZ_SUBTOTALS = {"Tanzania Mainland", "Tanzania Zanzibar"}
TZ_NAMES = {
    "Arusha",
    "Dar es Salaam",
    "Dodoma",
    "Geita",
    "Iringa",
    "Kagera",
    "Kaskazini Pemba",
    "Kaskazini Unguja",
    "Katavi",
    "Kigoma",
    "Kilimanjaro",
    "Kusini Pemba",
    "Kusini Unguja",
    "Lindi",
    "Manyara",
    "Mara",
    "Mbeya",
    "Mjini Magharibi",
    "Morogoro",
    "Mtwara",
    "Mwanza",
    "Njombe",
    "Pwani",
    "Rukwa",
    "Ruvuma",
    "Shinyanga",
    "Simiyu",
    "Singida",
    "Songwe",
    "Tabora",
    "Tanga",
}
TZ = Gazetteer((n, n) for n in TZ_NAMES | TZ_SUBTOTALS | {"Tanzania"})


def consolidate(records):
    """Collapse identical labeled rows within a numbered table with a retained trail."""
    seen = {}
    for c in records:
        info = c.validation_results.get("layout", {})
        if not (
            info.get("table_number")
            and c.observation_year
            and c.administrative_area
            and c.normalized_value is not None
            and not info.get("quarantine")
        ):
            yield c
            continue
        k = (
            c.document_sha256,
            c.iso3,
            info["table_number"],
            c.indicator_name,
            c.observation_year,
            c.administrative_area,
            c.original_raw_text,
            c.unit,
            info["scope"],
        )
        if k in seen:
            seen[k].validation_results.setdefault("repeated_evidence", []).append(
                c.to_dict()
            )
        else:
            seen[k] = c
            yield c


def reconcile(records):
    """Annotate only compatible disjoint scopes. Retain conflicting evidence."""
    grouped = defaultdict(list)
    for c in records:
        info = c.validation_results.get("layout")
        if not info:
            continue
        grouped[
            c.iso3,
            info.get("sector"),
            c.observation_year,
            c.indicator_name,
            c.unit,
            c.document_sha256,
            info.get("table_number"),
        ].append(c)
    for (iso, sector, year, *_), group in grouped.items():
        scopes = defaultdict(list)
        for c in group:
            meta = c.validation_results["layout"]
            scopes[meta["scope"], c.administrative_area].append(c)
            if "quarantine" in meta:
                c.warnings.append(meta["quarantine"])
        for entries in scopes.values():
            if len(entries) > 1:
                for c in entries:
                    c.validation_results["quarantine"] = (
                        "multiple readings of same scope"
                    )
                    c.warnings.append("Duplicate or conflicting scope")
        if iso == "EGY" and sector and year:
            from .ocr_engine import EGYPT_GOVERNORATES_AR_TO_EN

            expected = set(EGYPT_GOVERNORATES_AR_TO_EN.values())
        elif iso == "TZA" and year:
            expected = TZ_NAMES
        else:
            continue
        totals = [v[0] for (scope, _), v in scopes.items() if scope == "total"]
        regions = {
            name: v[0] for (scope, name), v in scopes.items() if scope == "region"
        }
        if len(totals) != 1:
            continue
        total = totals[0]
        if (
            set(regions) != expected
            or any(len(v) != 1 for v in scopes.values())
            or any(
                type(c.normalized_value) is not int
                or c.normalized_value < 0
                or "quarantine" in c.validation_results["layout"]
                for c in group
            )
        ):
            total.validation_results["reconciliation"] = (
                "incomplete or ambiguous partition"
            )
            continue
        regional_sum = sum(c.normalized_value for c in regions.values())
        total.validation_results.update(
            regional_sum=regional_sum,
            reconciliation="matched"
            if regional_sum == total.normalized_value
            else "conflict",
        )
        if regional_sum != total.normalized_value:
            for c in group:
                c.validation_results["quarantine"] = "regional sum conflict"
                c.warnings.append("Regional sum conflict")


def cross_check(rows, witness, page):
    """Resolve swapped bilingual labels only with independent bed AND count pairs."""
    if len(rows) != 2:
        return False
    choices = set(rows[0].layout["alternatives"])
    if len(choices) != 2 or set(rows[1].layout["alternatives"]) != choices:
        return False
    evidence = defaultdict(list)
    for line in witness.splitlines():
        for area in choices:
            hit = re.match(
                r"^(?:The\s+)?" + re.escape(area) + r"\s+(\d+)\s+(\d+)\b",
                line.strip(),
                re.IGNORECASE,
            )
            if hit:
                evidence[area].append(hit.groups())
    if any(len(evidence[k]) != 1 for k in choices):
        return False
    resolved = []
    for c in rows:
        pair = (c.layout.get("adjacent_beds"), clean(c.original_raw_text))
        names = [a for a in choices if evidence[a][0] == pair]
        if len(names) != 1:
            return False
        resolved.append(names[0])
    if set(resolved) != choices:
        return False
    for c, name in zip(rows, resolved):
        c.administrative_area = name
        c.layout.update(
            corroboration={
                "page": page,
                "area": name,
                "basis": "same year, beds and hospitals",
            },
            original_conflict=c.layout.pop("quarantine"),
        )
    return True


def corroborate(path, candidates, check):
    """Bounded OCR-only follow-up. Never use the benchmark or a PDF text layer."""
    from pathlib import Path
    from tempfile import TemporaryDirectory

    from .document_provider import ProviderError, run
    from .ocr_engine import pdf_length

    pending = defaultdict(list)
    for c in candidates:
        info = c.layout or {}
        if (
            info.get("sector") == "government"
            and len(info.get("alternatives", [])) == 2
            and info.get("adjacent_beds")
            and c.document_year
            and info.get("quarantine") == "ambiguous or unknown geographic label"
        ):
            pending[c.page_number, c.document_year].append(c)
    for (start, year), group in list(pending.items())[:1]:
        if len(group) != 2:
            continue
        with TemporaryDirectory() as temp:
            prefix = str(Path(temp) / "evidence")

            def read(p, thumb, prefix=prefix):
                options = (
                    ["-scale-to", "1800", "-H", "265"]
                    if thumb
                    else ["-scale-to", "3308"]
                )
                run(
                    [
                        "pdftoppm",
                        "-singlefile",
                        "-gray",
                        "-f",
                        str(p),
                        "-l",
                        str(p),
                        *options,
                        str(path),
                        prefix,
                    ],
                    check,
                )
                return run(
                    ["tesseract", prefix + ".pgm", "stdout", "-l", "eng", "--psm", "6"],
                    check,
                )

            try:
                for p in range(start + 1, min(start + 20, pdf_length(path)) + 1):
                    check()
                    title = read(p, True)
                    if not (
                        year in title
                        and re.search(
                            "beds in hospitals of the ministry of health",
                            title,
                            re.IGNORECASE,
                        )
                    ):
                        continue
                    body = read(p, False)
                    if year in body and cross_check(group, body, p):
                        break
            except (ProviderError, OSError) as exc:
                check()
                for c in group:
                    c.layout["corroboration_error"] = str(exc)
