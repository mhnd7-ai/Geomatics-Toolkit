"""Secondary reads on raster geometry only. No document IDs or reference answers."""

import itertools
import re
from dataclasses import replace

from .hospital_intelligence import tess
from .hospital_semantics import (
    box,
    date_info,
    indicator,
    lines,
    norm,
    number,
    owners,
    phrase,
    scope,
    terms,
)


def remove_grid(img):
    magic, dims, depth, pixels = img.read_bytes().split(b"\n", 3)
    width, height = map(int, dims.split())
    if magic != b"P5" or len(pixels) != width * height or depth != b"255":
        raise ValueError("Bad raster")
    b = pixels.translate(bytes([0] * 140 + [255] * 116))
    for _ in range(2):
        b = b"".join(
            re.sub(b"\x00{65,}", lambda m: b"\xff" * len(m[0]), b[i : i + width])
            for i in range(0, len(b), width)
        )
        b = b"".join(b[i::width] for i in range(width))
        width, height = height, width
    dest = img.with_name("lines.pgm")
    dest.write_bytes(b"\n".join((magic, dims, depth, b)))
    return dest, (width, height), pixels


def record(p, w, row, header, area, year, reason, anchor, context, method="ocr-repair"):
    cal, y = date_info(year)
    return {
        "page": p,
        "row": round(w.cy),
        "column": round(w.cx),
        "table": f"{p}.{round(anchor.cy)}",
        "header": header,
        "area": area,
        "raw_year": year,
        "raw": norm(w.text).rstrip(",."),
        "original_token": w.text,
        "method": method,
        "ai": False,
        "detected_calendar": cal or "unknown",
        "observed_year": y,
        "publication_date_label": "",
        "calendar_explicit": bool(year),
        "aggregation": "forbidden until scope and duplicate review",
        "ownership": owners(header),
        "unit": "hospitals",
        "scope": scope(area),
        "title": context,
        "section": context,
        "rule": reason,
        "confidence": w.confidence,
        "cell_box": box([w]),
        "row_box": box(row),
        "table_box": box(row + [anchor]),
        "header_box": box([anchor]),
        "orientation_ccw": 0,
        "warnings": ["Check geography, period and statistical scope"],
        "ocr": {"engine": "tesseract", "confidence": w.confidence, "bbox": box([w])}
        if method.startswith("ocr")
        else None,
    }


def prose(words, p, method="ocr-repair"):
    ordered = [w for row in lines(words) for w in row]
    for i, start in enumerate(ordered):
        if terms(start.text) != "in":
            continue
        span = ordered[i : i + 55]
        text = phrase(span)
        m = re.match(
            r"In (?:the )?([^.,;\d]{2,58}),? as (?:at|of) (?:[A-Za-z]+ )?((?:19|20)\d\d),? there (?:were|are) ",
            text,
            re.IGNORECASE,
        )
        if not m:
            continue
        offset = 0
        for j, w in enumerate(span):
            if offset >= m.end() and j + 2 < len(span):
                label = phrase(span[j + 1 : j + 3]).rstrip(",.")
                if number(w) and re.fullmatch(
                    r"(?:regional|district|speciali[sz]ed|general|private|public|university|military|teaching) hospitals?",
                    label,
                    re.IGNORECASE,
                ):
                    yield record(
                        p,
                        w,
                        span[: j + 3],
                        label,
                        m[1],
                        m[2],
                        "dated enumeration",
                        start,
                        text[: offset + len(w.text) + len(label) + 1],
                        method,
                    )
                if w.text.endswith((".", ";")):
                    break
            offset += len(w.text) + 1


def joined(row):
    out = []
    for w in row:
        if out and (terms(out[-1].text), terms(w.text)) in {
            ("h", "ospitals"),
            ("b", "eds"),
        }:
            prev = out.pop()
            w = replace(prev, text=prev.text + w.text, w=w.x + w.w - prev.x)
        if w.text not in ("|", "_"):
            out.append(w)
    return out


def partition(words, p):
    rows = [joined(r) for r in lines(words)]
    for i, row in enumerate(rows):
        hospitals = [w for w in row if indicator(w.text) == "hospital"]
        if len(hospitals) < 2 or not any(indicator(w.text) == "beds" for w in row):
            continue
        above = rows[max(0, i - 10) : i]
        totals = [w for line in above for w in line if terms(w.text) == "total"]
        titles = [
            line
            for line in above
            if re.search(r"\btable\b", terms(phrase(line)))
            and indicator(phrase(line)) == "beds"
            and "hospital" in terms(phrase(line))
        ]
        if len(totals) != 1 or len(titles) != 1:
            continue
        dates = set(re.findall(r"\b(?:19|20)\d{2}\b", phrase(titles[0])))
        if len(dates) != 1:
            continue
        h = min(hospitals, key=lambda w: abs(w.cx - totals[0].cx))
        gap = min(abs(h.cx - w.cx) for w in row if indicator(w.text) == "beds")
        if abs(h.cx - totals[0].cx) > gap * 0.8:
            continue
        for line in rows[i + 1 :]:
            if re.search(r"source|table|note", terms(phrase(line))):
                break
            values = [w for w in line if number(w) and abs(w.cx - h.cx) < gap * 0.45]
            if len(values) != 1:
                continue
            n = values[0]
            label = [
                w
                for w in words
                if w.cx < min(a.x for a in row) - 50
                and abs(w.cy - n.cy) < max(95, n.h * 1.4)
                and re.search("[a-zA-Z]", w.text)
            ]
            if not label:
                continue
            area = phrase(sorted(label, key=lambda w: w.x))
            r = record(
                p,
                n,
                line,
                "Total Hospitals",
                area,
                next(iter(dates)),
                "paired bed and count headers",
                h,
                phrase(titles[0]),
            )
            r["label_box"] = box(label)
            r["warnings"].append("Verify OCR place spelling against local codes")
            yield r
            if terms(area) == "total":
                break


def strip(words, p, size, pixels, directory, check):
    width, height = size
    rows = [joined(r) for r in lines(words)]
    for a, row in itertools.pairwise(rows):
        dates = [w for w in a if re.fullmatch(r"(?:19|20)\d{2}", w.text)]
        if len(dates) < 3 or len({w.text for w in dates}) != len(dates):
            continue
        labels = [w for w in row if w.cx < dates[0].x and not number(w)]
        label = phrase(labels)
        if indicator(label) != "hospital" or "%" in label:
            continue
        counts = [w for w in row if number(w)]
        if len(counts) != len(dates):
            continue
        pitch = min(y.cx - x.cx for x, y in itertools.pairwise(dates))
        if any(abs(x.cx - y.cx) > pitch * 0.4 for x, y in zip(dates, counts)):
            continue
        # Reread a narrow physical strip. Do not impute missing years or cells.
        top = max(0, int(min(w.y for w in counts) * height / 10000) - 10)
        bottom = min(height, int(max(w.y + w.h for w in counts) * height / 10000) + 10)
        if not 6 < bottom - top < height * 0.06:
            continue
        image = directory / "row.pgm"
        data = b"".join(
            bytes([0 if v < 161 else 255]) * 3
            for v in pixels[top * width : bottom * width]
        )
        data = b"".join(
            data[j : j + 3 * width] * 3 for j in range(0, len(data), 3 * width)
        )
        image.write_bytes(
            f"P5\n{3 * width} {3 * (bottom - top)}\n255\n".encode() + data
        )
        extra = tess(image, "eng", (width * 3, height * 3), check, dy=top * 3, psm=7)
        for date, count in zip(dates, counts):
            hits = [
                w for w in extra if number(w) and abs(w.cx - date.cx) < pitch * 0.38
            ]
            n = hits[0] if len(hits) == 1 else count
            item = record(
                p, n, row, label, "", date.text, "year strip retry", date, phrase(a)
            )
            if n.text != count.text:
                item["alternative"] = count.text
                item["quarantine"] = "numeric disagreement"
                item["warnings"].append("Review both strip readings")
            yield item


def apply_calendar(records, words):
    """Require either a calendar marker at the start of an aligned date run
    or a unique year in an explicitly labelled statistical header."""
    for r in records:
        if r.get("observed_year") or r.get("orientation_ccw"):
            continue
        top = (r.get("header_box") or r["row_box"])[1]
        nearby = [w for w in words if top - 1450 < w.cy < top]
        text = terms(phrase([w for row in lines(nearby) for w in row]))
        raw = norm(r.get("raw_year", "")).strip(" -–")
        if re.fullmatch("1[34]\\d{2}", raw) and "جدول" in text:
            runs = re.findall(r"عام\s+(1[34]\d{2})\s*ه\s+الي\s+(1[34]\d{2})\s*ه", text)
            if len(runs) == 1 and runs[0][0] <= raw <= runs[0][1]:
                r.update(
                    observed_year=int(raw), detected_calendar="hijri", date_context=text
                )
        if raw:
            continue
        years = [w for w in nearby if re.fullmatch("(19|20)\\d{2}", norm(w.text))]
        if (
            len(years) == 1
            and re.search("annee|year|السنة|سنة", text)
            and not re.search("publication|published|source", text)
        ):
            r.update(
                observed_year=int(norm(years[0].text)),
                raw_year=years[0].text,
                detected_calendar="gregorian",
                date_context=text,
            )


def group_hints(words, records):
    """Associate repeated facility subcolumns with the nearest explicit year group.
    Keep hints separate from assigned years and counts. Never sum across sectors.
    """
    bands = []
    recent = []
    for line in lines(words):
        years = [
            (w.cx, norm(w.text).lstrip("ه"))
            for w in line
            if re.fullmatch("ه1[34]\\d{2}", norm(w.text))
        ]
        if len(years) > 1 and len({v for _, v in years}) == len(years):
            recent = years
            continue
        sub = [w for w in line if indicator(w.text) == "hospital"]
        if not recent or len(sub) != len(recent):
            continue
        spacing = min(b[0] - a[0] for a, b in itertools.pairwise(recent))
        if any(abs(x - w.cx) >= spacing * 0.46 for w, (x, y) in zip(sub, recent)):
            continue
        bands.append((sub, recent, line))
        recent = []
    for r in records:
        x, t, b, _ = r["cell_box"]
        groups = [group for group in bands if group[0][0].cy < t]
        if not groups:
            continue
        heads, years, line = groups[-1]
        center = (x + b) / 2
        n = min(range(len(heads)), key=lambda j: abs(heads[j].cx - center))
        target = heads[n]
        others = [
            w
            for w in line
            if w != target and len(w.text) > 2 and terms(w.text) not in ("عدد", "ددع")
        ]
        if not others or abs(target.cx - center) >= min(
            abs(w.cx - center) for w in others
        ):
            r["quarantine"] = "near competing subcolumn"
            continue
        r["proposed_period"] = {
            "year": int(years[n][1]),
            "calendar": "hijri",
            "anchor": box([target]),
            "review": "required",
        }
        caption = phrase([w for w in words if target.cy - 1300 < w.cy < target.cy])
        if re.search("صاخلا|الخاص", caption):
            r["sector_hint"] = "private"
        elif re.search("ةحصلا ةرازو|وزارة الصحة", caption):
            r["sector_hint"] = "ministry"
