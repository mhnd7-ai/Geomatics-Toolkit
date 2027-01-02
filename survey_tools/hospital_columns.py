"""Named count columns and dated statements. Never infer a count by subtraction."""

import itertools
import re
from collections import Counter
from dataclasses import replace
from datetime import datetime
from statistics import median

from .hospital_repair import record
from .hospital_semantics import (
    box,
    date_info,
    indicator,
    lines,
    metadata_line,
    norm,
    owners,
    phrase,
    terms,
    year_cells,
)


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
    last_place = None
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
            place = m[4] or ""
            evidence = ""
            if place:
                last_place = i, place, text
            elif (
                last_place
                and i - last_place[0] <= 5
                and re.match(r"^(?:The most recent data|In |From )", text)
            ):
                between = " ".join(phrase(r) for r in rows[last_place[0] + 1 : i + 1])
                if not re.search(
                    r"\b(?:in|for|across|within) [A-Z]|\b(?:region|district|province|state|table|figure|country)\b",
                    between,
                ):
                    place = last_place[1]
                    evidence = last_place[2]
            for item in make(m[2], m[3], m[1], place, "country context"):
                if evidence:
                    item["area_evidence"] = evidence
                    item["warnings"].append(
                        "Inferred place from nearby dated statement, verify"
                    )
                yield item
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
    cal, _ = date_info(text)
    if cal and cal != "ambiguous":
        return text
    text = re.sub(r"^(\d{2}\.\d{2})\s+(\d{4})$", r"\1.\2", text)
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
        names = [
            w for w in cells if columns[0] - 2.13 * gap < w.cx < columns[0] - 0.52 * gap
        ]
        area = phrase(names).strip("=~«- .,*’‘'®|")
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
            item.update(
                area_box=box(names),
                name_confidence=min(
                    (
                        w.confidence or 0
                        for w in names
                        if any(c.isalpha() for c in w.text)
                    ),
                    default=0,
                ),
                period_text=raw_date,
                scope="reported area",
            )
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
    candidates = []
    original = None
    try:
        out = image.with_name("grid.pgm")
        for scale, thresholds in (
            (3509, (145, 155, 135)),
            (3000, (165, 175)),
            (4000, (155,)),
        ):
            poll()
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
                    str(scale),
                    str(path),
                    str(out.with_suffix("")),
                ],
                poll,
            )
            prefix, dims, depth, data = out.read_bytes().split(b"\n", 3)
            if prefix != b"P5" or depth != b"255":
                break
            size = tuple(map(int, dims.split()))
            if original is None and len(data) == size[0] * size[1]:
                original = (data, *size)
            for cutoff in thresholds:
                poll()
                mask = data.translate(bytes([0] * cutoff + [255] * (256 - cutoff)))
                out.write_bytes(b"\n".join((prefix, dims, depth, mask)))
                rows = paired(tess(out, "eng", size, poll), p)
                for r in rows:
                    r["grid_profile"] = [scale, cutoff]
                emit(
                    {
                        "event": "grid_retry",
                        "page": p,
                        "scale": scale,
                        "threshold": cutoff,
                        "records": len(rows),
                    }
                )
                candidates.append(rows)
                if (
                    rows
                    and len(rows) % 3 == 0
                    and not any("quarantine" in r for r in rows)
                    and len(candidates) >= 2
                    and all(r["name_confidence"] >= 0.75 for r in rows)
                ):
                    return refine_labels(
                        choose_grid(candidates, emit), original, image, poll, emit
                    )
            if not any(candidates):
                break
    except (ValueError, OSError, ProviderError) as exc:
        poll()
        emit({"event": "grid_failed", "page": p, "reason": str(exc)})
    return refine_labels(choose_grid(candidates, emit), original, image, poll, emit)


def choose_grid(candidates, emit):
    """Align normalized page geometry. One vote per profile and physical row."""

    def rank(batch):
        return (
            sum(not r.get("quarantine") for r in batch),
            len(batch),
            sum(r.get("confidence") or 0 for r in batch),
        )

    best = max(candidates, key=rank, default=[])
    result = []
    for cell in best:
        r = dict(cell)
        group = {s["header"]: s for s in best if abs(s["row"] - r["row"]) < 55}
        aligned = []
        for batch in candidates:
            peers = [
                s
                for s in batch
                if abs(s["row"] - r["row"]) < 55
                and s["header"] in group
                and abs(s["column"] - group[s["header"]]["column"]) < 90
            ]
            if len({(s["area"], s["period_text"]) for s in peers}) == 1 and any(
                s["raw"] == group[s["header"]]["raw"] for s in peers
            ):
                aligned.append(peers[0])
        r["row_evidence"] = [
            {
                k: s.get(k)
                for k in (
                    "area",
                    "period_text",
                    "grid_profile",
                    "name_confidence",
                    "area_box",
                )
            }
            for s in aligned
        ]
        votes = Counter(
            s["raw_year"] for s in aligned if s["raw_year"] and s["area"] == r["area"]
        )
        if len(votes) > 1:
            winner, n = votes.most_common(1)[0]
            r["warnings"].append("Disputed row period. Check aligned readings")
            if 2 * n <= sum(votes.values()):
                r["quarantine"] = "unresolved competing periods"
            elif winner != r["raw_year"]:
                source = next(
                    s
                    for s in aligned
                    if s["raw_year"] == winner and s["area"] == r["area"]
                )
                for field in (
                    "period_text",
                    "raw_year",
                    "observed_year",
                    "detected_calendar",
                    "calendar_explicit",
                ):
                    r[field] = source[field]
        compatible = [s for s in aligned if s["raw_year"] == r["raw_year"]]
        labels = Counter(s["area"] for s in compatible)
        if len(labels) > 1:

            def quality(s, labels=labels):
                return s["name_confidence"] + min(labels[s["area"]] - 1, 2) * 0.12

            first = max(compatible, key=quality)
            other = max(quality(s) for s in compatible if s["area"] != first["area"])
            if quality(first) - other > 0.10 and first["name_confidence"] >= 0.5:
                r["area"] = first["area"]
                r["name_confidence"] = first["name_confidence"]
            r["warnings"].append("Conflicting geographic labels, verify original")
        r["selection_reason"] = (
            "Count/bed alignment, partition checks, row date agreement and OCR confidence"
        )
        result.append(r)
    emit(
        {
            "event": "grid_selection",
            "selected": len(result),
            "readings": sum(map(len, candidates)),
        }
    )
    return result


def hierarchy(rows, p, method, prior=None):
    """Use unambiguous ownership headings over an aligned year band."""
    schema = None
    result = []
    if (
        prior
        and prior[0] == p - 1
        and re.search(
            r"continued|suite du tableau|continuacion|تابع",
            norm(" ".join(phrase(row) for row in rows[:3])),
        )
    ):
        schema = prior[1]
    for i, row in enumerate(rows):
        text = phrase(row)
        dates = year_cells(row)
        if len(dates) >= 2 and len(dates) == sum(
            bool(count(w)) or any(w == a for a, _ in dates) for w in row
        ):
            schema = None
            dates.sort(key=lambda a: a[0].cx)
            gap = min(b.cx - a.cx for (a, _), (b, _) in itertools.pairwise(dates))
            if gap <= 0 or len({norm(y) for _, y in dates}) < 2:
                continue
            parents = rows[max(0, i - 2) : i]
            context = " ".join(phrase(a) for a in parents)
            if indicator(context, structured=True) != "hospital" or metadata_line(
                context
            ):
                continue
            labels = [w for a in parents for w in a if owners(w.text)]
            if len(labels) < 2:
                continue
            columns = []
            for w, y in dates:
                ranked = sorted(labels, key=lambda a, w=w: abs(a.cx - w.cx))
                if (
                    abs(ranked[0].cx - w.cx) > gap
                    or abs(ranked[1].cx - w.cx) - abs(ranked[0].cx - w.cx) < gap * 0.2
                ):
                    break
                own = owners(ranked[0].text)
                if len(own) != 1:
                    break
                columns.append((w.cx, y, ranked[0].text, own[0]))
            if (
                len(columns) == len(dates)
                and len({(c[3], norm(c[1])) for c in columns}) == len(columns)
                and len({c[3] for c in columns}) >= 2
            ):
                schema = (columns, gap, context)
            continue
        if not schema:
            continue
        if metadata_line(text) or indicator(text, structured=True) != "unknown":
            schema = None
            continue
        columns, gap, context = schema
        left = [w for w in row if w.cx < columns[0][0] - 0.5 * gap and not count(w)]
        right = [w for w in row if w.cx > columns[-1][0] + 0.5 * gap and not count(w)]
        if bool(left) == bool(right):
            continue
        area = phrase(left or right)
        if not any(c.isalpha() for c in area) or "%" in text:
            continue
        for center, y, label, _ in columns:
            hits = [a for a in row if abs(a.cx - center) < gap * 0.4]
            if len(hits) == 1 and count(hits[0]):
                result.append(
                    record(
                        p,
                        hits[0],
                        row,
                        "Hospitals " + label,
                        area,
                        y,
                        "ownership over years",
                        row[0],
                        context,
                        method,
                    )
                )
    return result, (p, schema) if schema and result else None


def validated_rows(rows, national, emit):
    """Deduplicate only corroborated, unqualified multi-year repeats."""

    def key(r):
        return (terms(r["header"]), r["unit"], tuple(r.get("ownership", [])))

    repeats = {}
    for r in rows:
        if r.get("rule") != "facility type by year":
            continue
        if r["scope"] == "national" and r.get("raw_year") and not r.get("quarantine"):
            national.setdefault(key(r), {}).setdefault(
                (r["raw_year"], r["raw"]), r["page"]
            )
        if r["scope"] == "unknown" and not r.get("area"):
            repeats.setdefault(key(r), []).append(r)
    confirmed = {
        k
        for k, group in repeats.items()
        if len({r["raw_year"] for r in group}) >= 2
        and all(
            national.get(k, {}).get((r["raw_year"], r["raw"]), r["page"]) < r["page"]
            for r in group
        )
    }
    for r in rows:
        reason = ""
        if (
            r.get("rule") == "facility type by year"
            and r["scope"] == "unknown"
            and not r.get("area")
            and key(r) in confirmed
        ):
            reason = "Repeated national series without independent geographic label"
        elif r.get("rule") == "column" and re.search(
            r"^(?:web report\b|\d+[- ](?:lowest|highest)\b|\d+(?:[.,]\d+)?\s+(?:million|billion)\b)",
            terms(r.get("area", "")).strip(),
        ):
            reason = "Chart axis or publication metadata in geographic field"
        if reason:
            emit({"event": "excluded", "reason": reason, "evidence": r})
        else:
            yield r


def refine_labels(rows, original, image, poll, emit):
    """Re-read disputed labels from the original grayscale, never from reference lists."""
    from .document_provider import ProviderError
    from .hospital_intelligence import tess

    if not original:
        return rows
    data, width, height = original
    target = image.with_name("label.pgm")
    attempts = {}
    for r in rows:
        options = r["row_evidence"]
        names = {s["area"] for s in options}
        if len(names) < 2 or r["name_confidence"] >= 0.8:
            continue
        bounds = next(
            (
                s["area_box"]
                for s in options
                if s["grid_profile"][0] == max(width, height)
            ),
            None,
        )
        if not bounds:
            continue
        key = tuple(bounds)
        if key not in attempts:
            if len(attempts) >= 8:
                continue
            x, y, a, b = bounds
            pad = (b - y) * 0.65
            x0 = max(0, int((x * width - pad * height) / 10000))
            x1 = min(width, int((a * width + pad * height) / 10000))
            y0 = max(0, int((y - pad) * height / 10000))
            y1 = min(height, int((b + pad) * height / 10000))
            if x1 <= x0 or y1 <= y0 or (x1 - x0) * (y1 - y0) > width * height * 0.03:
                continue
            region = b"".join(
                data[j * width + x0 : j * width + x1] for j in range(y0, y1)
            )
            size = x1 - x0, y1 - y0
            readings = attempts[key] = []
            try:
                for buf in (region, region.translate(bytes([0] * 175 + [255] * 81))):
                    poll()
                    target.write_bytes(b"P5\n%d %d\n255\n" % size + buf)
                    words = tess(target, "eng", size, poll, psm=7)
                    readings.append(
                        (
                            phrase(words),
                            min((w.confidence or 0 for w in words), default=0),
                        )
                    )
            except (ProviderError, OSError, ValueError) as exc:
                poll()
                emit(
                    {
                        "event": "label_retry_failed",
                        "page": r["page"],
                        "reason": str(exc),
                    }
                )
            emit(
                {
                    "event": "label_retry",
                    "page": r["page"],
                    "box": bounds,
                    "reads": readings,
                }
            )
        reads = attempts[key]
        r["label_retry"] = reads
        if (
            len(reads) == 2
            and reads[0][0] == reads[1][0]
            and reads[0][0] in names
            and min(x[1] for x in reads) >= 0.75
        ):
            r["area"] = reads[0][0]
            r["name_confidence"] = min(x[1] for x in reads)
            r["selection_reason"] += "; matched both isolated label reads"
    return rows
