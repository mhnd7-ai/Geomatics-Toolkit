"""Named count columns and dated statements. Never infer a count by subtraction."""

import itertools
import re
from dataclasses import replace
from datetime import datetime
from statistics import median

from .hospital_repair import record
from .hospital_semantics import box, lines, norm, phrase, terms


def count(w):
    return re.fullmatch(r"[0-9]{1,12}", norm(w.text))


def series(rows, p, method):
    """Use the printed annual row and aligned count heading, never shift over blanks."""
    for i, header in enumerate(rows):
        anchors = [
            w
            for w in header
            if terms(w.text)
            in {"krankenhauser", "hospitals", "hospitales", "hopitaux", "hospitais"}
        ]
        if len(anchors) != 1 or len(header) > 32:
            continue
        head = anchors[0]
        context = phrase([w for r in rows[max(0, i - 6) : i + 2] for w in r])
        if not re.search(r"\b(jahr|years?|ano|anos|annee)\b", norm(context)):
            continue
        if re.search(
            r"\b(per|rate|density|prozent der krankenhauser|percentage)\b|%",
            norm(phrase(header)),
        ):
            continue
        region = re.search(
            r"\bin ([^,;]{1,60}?) von (?:19|20)\d\d bis (?:19|20)\d\d", context
        )
        area = region[1] if region else ""
        sector = re.search(
            r"\b(government|private|public) sector", context, re.IGNORECASE
        )
        label = head.text + (" " + sector[1] if sector else "")
        group = []
        for row in rows[i + 1 :]:
            year = norm(row[0].text).rstrip(".…")
            if not re.fullmatch("(19|20)[0-9]{2}", year):
                if group:
                    break
                continue
            if len(row) < 3:
                break
            group.append((year, row))
        if len({y for y, _ in group}) < 2:
            continue
        for year, row in group:
            slot = [w for w in row[1:] if head.x <= w.cx <= head.x + head.w]
            if len(slot) != 1 or not count(slot[0]):
                continue
            item = record(
                p,
                slot[0],
                row,
                label,
                area,
                year,
                "annual column",
                head,
                context,
                method,
            )
            if area:
                item["scope"] = "regional"
            yield item


def ownership(rows, p, method):
    for i, h in enumerate(rows):
        if len(h) != 3:
            continue
        types = [norm(w.text).split("-")[0] for w in h]
        if set(types) != {"publicos", "privados", "total"}:
            continue
        title = phrase(rows[i - 1]) if i else ""
        date = re.search(r"\bano\s*((?:19|20)\d\d)\b", norm(title))
        if not date or not re.search(
            r"\bhospitales\s+segun\s+dependencia\b", norm(title)
        ):
            continue
        for j in range(i + 1, len(rows)):
            row = rows[j]
            if len(row) < 4:
                if norm(phrase(row)) == "de":
                    continue
                break
            if not all(count(w) for w in row[-3:]):
                break
            if any(abs(w.cx - a.cx) > max(a.w, 1.5 * w.w) for w, a in zip(row[-3:], h)):
                continue
            area = phrase(row[:-3])
            if j + 1 < len(rows) and norm(phrase(rows[j + 1])) == "de":
                area += " de"
            values = {t: int(norm(w.text)) for t, w in zip(types, row[-3:])}
            for a, w, t in zip(h, row[-3:], types):
                result = record(
                    p,
                    w,
                    row,
                    "Hospitales " + a.text,
                    area,
                    date[1],
                    "ownership columns",
                    a,
                    title,
                    method,
                )
                result.update(
                    scope="national" if norm(area) == "total" else "regional",
                    ownership={
                        "publicos": ["government"],
                        "privados": ["private"],
                        "total": [],
                    }[t],
                )
                if values["total"] != values["publicos"] + values["privados"]:
                    result["quarantine"] = "sector disagreement"
                yield result
            if norm(area) == "total":
                break


def institutions(rows, p, method):
    """Use the Japanese facility count band, excluding change and percentage columns."""
    for i, row in enumerate(rows):
        if not phrase(row).startswith("施設数 "):
            continue
        limit = next((w.x for w in row if "対前年" in w.text), None)
        if not limit:
            continue
        for j in range(i + 1, min(i + 4, len(rows))):
            dates = [
                w
                for w in rows[j]
                if w.cx < limit and re.fullmatch(r"\((19|20)\d{2}\)", norm(w.text))
            ]
            if len(dates) >= 2:
                break
        else:
            continue
        gap = min(b.cx - a.cx for a, b in itertools.pairwise(dates))
        if gap <= 0:
            continue
        for data in rows[j + 1 : j + 20]:
            label = "".join(w.text for w in data if w.cx < dates[0].cx - gap / 2)
            if label not in ("病院", "精神科病院", "一般病院"):
                continue
            for d in dates:
                parts = [w for w in data if abs(w.cx - d.cx) < gap / 2]
                if not parts or not all(count(w) for w in parts):
                    continue
                if any(len(w.text) != 3 for w in parts[1:]):
                    continue
                w = replace(parts[0], text="".join(t.text for t in parts))
                item = record(
                    p,
                    w,
                    data,
                    label,
                    "",
                    norm(d.text)[1:-1],
                    "facility type by year",
                    row[0],
                    phrase(row),
                    method,
                )
                item.update(
                    cell_box=box(parts),
                    scope="national"
                    if any("全国" in phrase(a) for a in rows[:i])
                    else "unknown",
                    original_token=phrase(parts),
                )
                yield item


def narrative(rows, p, method):
    """Direct predicates only. Keep fiscal periods intact and preserve panel names."""
    for i, row in enumerate(rows):
        text = phrase(row)
        if not re.search(r"\d", text):
            continue
        context = text + " " + (phrase(rows[i + 1]) if i + 1 < len(rows) else "")

        def make(value, label, year, area, scope, row=row, context=context):
            slots = [w for w in row if w.text == value]
            if len(slots) != 1:
                return
            item = record(
                p,
                slots[0],
                row,
                label,
                area,
                year,
                "dated statement",
                row[0],
                context,
                method,
            )
            item["scope"] = scope
            yield item

        m = re.search(
            r"\b(?:[Ii]n|[Ff]rom) ((?:19|20)\d\d[-–]\d{2,4})[^.;]{0,34}?\bthere (?:were )?([0-9]+) ((?:public|private) hospitals)\b(?: in ([A-Z][a-z]+))?",
            text,
        )
        if m and not re.search(
            r"^\s*(?:per|beds|admissions|workers)\b", text[m.end() :], re.IGNORECASE
        ):
            yield from make(m[2], m[3], m[1], m[4] or "", "country context")
        m = re.search(
            r"\b([0-9]+) (public acute hospitals) in ([A-Z][a-z]+), all of which participated in the ([A-Z-]+) scheme in ((?:19|20)\d\d)\b",
            context,
        )
        if m:
            yield from make(m[1], m[2] + " " + m[4], m[5], m[3], "national panel")
        m = re.search(
            r"\bAs (?:on|of) (\d\d\.\d\d\.(?:19|20)\d\d) a total of (\d+) hospitals including (\d+) private hospitals have been empanelled across the country under the ([A-Z-]+) scheme",
            context,
        )
        if m:
            try:
                year = str(datetime.strptime(m[1], "%d.%m.%Y").year)
            except ValueError:
                continue
            for val, sector in [(m[2], "total"), (m[3], "private")]:
                yield from make(
                    val, "Hospitals " + m[4] + " " + sector, year, "", "national panel"
                )


def supplement(words, p, method, existing, emit):
    rows = lines(words)
    used = {tuple(r["cell_box"]) for r in existing}
    for rule in (series, ownership, institutions, narrative):
        for r in rule(rows, p, method):
            key = tuple(r["cell_box"])
            if key in used:
                continue
            used.add(key)
            existing.append(r)
    keep = []
    for r in existing:
        if re.search(
            r"\bmodel\s*$|\.{4,}|\bet al\.,", r["header"], re.IGNORECASE
        ) or re.search(r"^web report\b", r.get("area", ""), re.IGNORECASE):
            emit(
                {
                    "event": "excluded_noncount",
                    "page": p,
                    "header": r["header"],
                    "raw": r["raw"],
                    "box": r["cell_box"],
                }
            )
        else:
            keep.append(r)
    return keep


def period(raw):
    text = norm(raw).strip(" =.")
    if re.fullmatch(r"(?:19|20)\d{2}[-–]\d{2}", text):
        return text
    try:
        dt = datetime.strptime(text, "%d.%m.%Y")
    except ValueError:
        return ""
    return str(dt.year) if 1900 <= dt.year <= datetime.now().year else ""


def paired(words, p):
    """Detect repeated No./Beds subcolumns and use the row's own reporting period."""
    if not words:
        return []
    rows = lines(words)
    top = rows[:14]
    for i, row in enumerate(top):
        markers = [w for w in row if norm(w.text).strip(".") in ("no", "beds")]
        if len(markers) >= 4:
            break
    else:
        return []
    heading = sorted(
        [
            w
            for r in top[: i + 1]
            for w in r
            if norm(w.text) in ("rural", "urban", "total")
        ],
        key=lambda w: w.cy,
    )
    if len(heading) < 3:
        return []
    heads = sorted(heading[-3:], key=lambda w: w.cx)
    if {norm(w.text) for w in heads} != {"rural", "urban", "total"}:
        return []
    text = phrase([w for r in top[: i + 1] for w in r])
    if len(re.findall("hospitals", text, re.IGNORECASE)) < 2 or not re.search(
        "govt|government", text, re.IGNORECASE
    ):
        return []
    gap = median(b.cx - a.cx for a, b in itertools.pairwise(heads)) / 2
    if gap <= 0:
        return []
    # The name of each sector starts above its count column.
    sub = [w for w in words if abs(w.cy - row[0].cy) < gap * 0.22]
    columns = []
    for a in heads:
        slot = [
            w
            for w in sub
            if abs(w.cx - a.cx) < gap * 0.4 and norm(w.text).strip(".") == "no"
        ]
        if len(slot) != 1:
            return []
        columns.append(slot[0].cx)
    if (
        sum(
            any(
                abs(w.cx - x - gap) < gap * 0.35 and norm(w.text) == "beds" for w in sub
            )
            for x in columns
        )
        < 2
    ):
        return []
    result = []
    # Join words split into adjacent baselines by mild page skew.
    clusters = []
    for w in sorted(words, key=lambda w: w.cy):
        if w.cy <= row[0].cy + gap * 0.12:
            continue
        if not clusters or w.cy - clusters[-1][0].cy > gap * 0.13:
            clusters.append([])
        clusters[-1].append(w)
    for cluster in clusters:
        cells = sorted(cluster, key=lambda w: w.cx)
        area = phrase(
            [
                w
                for w in cells
                if columns[0] - 2.13 * gap < w.cx < columns[0] - 0.52 * gap
            ]
        ).strip("- .,*’‘'®|")
        if not area or not any(x.isalpha() for x in area):
            continue
        raw_date = phrase([w for w in cells if w.cx > columns[-1] + gap * 1.48])
        date = period(raw_date)
        values = {}
        for a, x in zip(heads, columns):
            aligned = [w for w in cells if abs(w.cx - x) < gap * 0.36]
            if len(aligned) != 1 or not count(aligned[0]):
                continue
            values[norm(a.text)] = (a, aligned[0])
        if len(values) < 2:
            continue
        conflict = len(values) == 3 and sum(
            int(values[k][1].text) for k in ("urban", "rural")
        ) != int(values["total"][1].text)
        for label, (a, w) in values.items():
            item = record(
                p,
                w,
                cells,
                "Government hospitals " + label,
                area,
                date,
                "paired count and bed columns",
                a,
                text,
                "ocr-count-grid",
            )
            item.update(period_text=raw_date, scope="reported area")
            if conflict or not date:
                item["quarantine"] = (
                    "partition disagreement" if conflict else "uncertain row period"
                )
            result.append(item)
    return result


def grid_retry(path, p, image, words, poll, emit):
    from .document_provider import ProviderError, run
    from .hospital_intelligence import tess

    text = phrase(words).lower()
    if words and not (
        ("rural" in text or "urban" in text) and ("beds" in text or "govt" in text)
    ):
        return []
    # Normalize the resolution without allocating a potentially enormous custom page.
    try:
        out = image.with_name("grid.pgm")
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
                "3509",
                str(path),
                str(out.with_suffix("")),
            ],
            poll,
        )
        prefix, dims, depth, data = out.read_bytes().split(b"\n", 3)
        if prefix != b"P5" or depth != b"255":
            return []
        size = tuple(map(int, dims.split()))
        candidates = []
        for cutoff in (145, 155, 135):
            poll()
            mask = data.translate(bytes([0] * cutoff + [255] * (256 - cutoff)))
            out.write_bytes(b"\n".join((prefix, dims, depth, mask)))
            rows = paired(tess(out, "eng", size, poll), p)
            emit(
                {
                    "event": "grid_retry",
                    "page": p,
                    "threshold": cutoff,
                    "records": len(rows),
                }
            )
            candidates.append(rows)
            if (
                len(rows) % 3 == 0
                and rows
                and sum("quarantine" not in r for r in rows) >= 0.9 * len(rows)
            ):
                break
        return max(
            candidates, key=lambda batch: sum("quarantine" not in r for r in batch)
        )
    except (ValueError, OSError, ProviderError) as exc:
        poll()
        emit({"event": "grid_failed", "page": p, "reason": str(exc)})
        return []
