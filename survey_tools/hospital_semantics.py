"""Conservative row and column interpretation. All output is unapproved evidence."""

import re
import unicodedata
from dataclasses import dataclass
from statistics import median

_SYMBOL_DIGITS = {0xF030 + i: str(i) for i in range(10)}


def norm(text):
    text = unicodedata.normalize("NFKD", text.translate(_SYMBOL_DIGITS)).casefold()
    return "".join(
        str(unicodedata.decimal(c)) if c.isdecimal() else c
        for c in text
        if unicodedata.category(c) not in {"Mn", "Cf"} and c != "ـ"
    ).translate(str.maketrans("ى", "ي"))


def terms(text):
    # Some PDF text streams contain visual-order Arabic tokens.
    value = norm(text)
    return re.sub(
        "[ء-ي]+",
        lambda m: (
            m[0][::-1]
            if m[0].startswith(
                (
                    "تايفشتسم",
                    "هرسا",
                    "ةرسا",
                    "ةنسلا",
                    "عومجملا",
                    "يلامجالا",
                    "صاخلا",
                    "يموكحلا",
                    "عاطقلا",
                    "لودجلا",
                    "يركسعلا",
                    "يعماجلا",
                )
            )
            else m[0]
        ),
        value,
    )


HOSP = re.compile(
    r"\b(?:hospitals?|hospitais|hospitaliers?|hopita(?:l|ux)|hopit|eph|chu|ehu)\b|مستشف"
)
EXCLUDE = {
    "beds": r"\b(?:betten|camas?|beds?|bods|lits?|leitos?|icu)\b|اسر[ةه]|سرير|病床|ベッド",
    "clinics": r"診療所|مستوصف|clinic|clinique|polyclinique|عياد",
    "centres": r"cent(?:er|re|ro)s?\b|مركز|مراكز",
    "laboratories": r"labora|مختبر|معامل",
    "pharmacies": r"pharmac|farmac|صيدل",
    "facilities": r"medical facilit|etablissements? de sante|establecimientos? sanitarios?|estabelecimentos? de saude|مرافق صحي|医療施設|medical establishments?|health facilities|منشات",
    "emergency": r"emergenc|urgenc|طوارئ",
    "workers": r"physician|healthcare personnel|personal sanitario|profissionais|arzte|医師|العاملين|طبيب|doctor|nurs|staff|personnel|worker|medicin|medecin|medico|اطباء|تمريض",
    "rate": r"\b(?:rate|ratio|percentages?|percent|porcentaje|prozent|pourcentage|taxa|tasa|割合|density|per|pour|par|por|taux)\b|%|٪|لكل|معدل|نسب",
    "activity": r"deaths?|mortality|outpatient|ambulatory|ingresos|internacoes|consultas|aufnahmen|入院|外来|زيارات|تردد|دخول|خروج|deces|obitos|وفيات|admission|discharge|patient|sejour|consultation|visits?|hospitalisation|hospitalization|مرضي",
}
OWNERS = {
    "government": r"\b(?:government|govt|public[ao]?s?|publiques?|estatal)\b|حكوم|العام",
    "private": r"\b(?:private|prive\w*|privad\w*)\b|خاص",
    "university": r"大学|univers|\b(?:chu|ehu)\b|جامع",
    "military": r"militar|軍|عسكر",
    "charitable": r"charit|beneficen|خيري",
    "specialized": r"speciali[sz]|especializ|تخصص",
}
FOOT = re.compile(r"^(?:source|note|fonte|المصدر|ملاحظ|\*|\(\d+\)\s)", re.IGNORECASE)
DATE = re.compile(
    r"(?<!\d)(?:fy\s*)?(?:1[34]\d{2}|19\d{2}|20\d{2})(?:\s*[-–/]\s*(?:\d{4}|\d{2}))?(?:\s*(?:ah\b|ه\b))?(?!\d)"
)
PUB = re.compile("published|publication|edition|اصدار|النشر|publicacao")
TOTAL = re.compile(r"\b(?:total|ensemble|national|countrywide)\b|اجمالي|المجموع")


def indicator(text, *, structured=False):
    t = terms(text)
    for kind, expr in EXCLUDE.items():
        if re.search(expr, t):
            return kind
    # Extended vocabulary needs a structural anchor, never a free-standing
    # mention in a directory, bibliography or clinical note.
    if structured and re.search(r"\b(?:hospitales|krankenhauser)\b|病院", t):
        return "hospital"
    return "hospital" if HOSP.search(t) else "unknown"


def owners(text):
    return [k for k, v in OWNERS.items() if re.search(v, terms(text))]


def date_info(raw):
    t = norm(raw).strip()
    match = DATE.fullmatch(t)
    if not match:
        return "", None
    hijri = t.endswith(("ه", "ah"))
    fiscal = "/" in t or t.startswith("fy")
    span = "-" in t or "–" in t
    if not hijri and not t.startswith(("19", "20", "fy")):
        return "ambiguous", None
    if fiscal or span:
        parts = re.findall(r"[0-9]+", t)
        start = int(parts[0])
        if not ((1300 <= start < 1500) if hijri else (1900 <= start < 2100)):
            return "ambiguous", None
        if len(parts) == 2:
            end = int(parts[1])
            if len(parts[1]) == 2:
                end += start // 100 * 100
                if end < start:
                    end += 100
            if end < start or (fiscal and end - start > 1) or (hijri and end >= 1500):
                return "ambiguous", None
        return ("hijri-" if hijri else "") + ("fiscal" if fiscal else "range"), None
    n = int(t[:4])
    if hijri and not 1300 <= n < 1500:
        return "ambiguous", None
    return ("hijri" if hijri else "gregorian"), n


@dataclass(frozen=True)
class Word:
    text: str
    x: float
    y: float
    w: float
    h: float
    confidence: float | None = None

    @property
    def cx(self):
        return self.x + self.w / 2

    @property
    def cy(self):
        return self.y + self.h / 2

    def turn(self):
        return Word(
            self.text, self.y, 10000 - self.x - self.w, self.h, self.w, self.confidence
        )


def box(words, turns=0):
    for _ in range((-turns) % 4):
        words = [w.turn() for w in words]
    x = min(w.x for w in words)
    y = min(w.y for w in words)
    return [
        round(k, 3)
        for k in (x, y, max(w.x + w.w for w in words), max(w.y + w.h for w in words))
    ]


def lines(words):
    groups = []
    for w in sorted(words, key=lambda t: t.cy):
        if not groups or abs(w.cy - groups[-1][0].cy) > 0.72 * max(
            w.h, groups[-1][0].h
        ):
            groups.append([])
        groups[-1].append(w)
    return [sorted(row, key=lambda t: t.x) for row in groups]


def phrase(words):
    return " ".join(w.text for w in words)


def number(w):
    return bool(re.fullmatch(r"(?:\d+|\d{1,3}(?:[,٬]\d{3})+)", norm(w.text)))


def scope(text):
    t = terms(text)
    if re.search(r"sub[- ]?total|sous.total|zwischensumme|小計|جزئي", t):
        return "subtotal"
    if re.search(r"national|countrywide|kingdom|الجمهوري|المملكه", t):
        return "national"
    if re.search(r"region(al)? total|province total|اجمالي المحافظة", t):
        return "regional total"
    if TOTAL.search(t):
        return "total"
    return "local_or_unknown"


def year_cells(row):
    found = []
    for i, w in enumerate(row):
        raw = w.text
        if not DATE.fullmatch(norm(raw)):
            continue
        if i and norm(row[i - 1].text) in ("ه", "fy"):
            raw = (
                raw + " " + row[i - 1].text
                if norm(row[i - 1].text) == "ه"
                else row[i - 1].text + " " + raw
            )
        elif i + 1 < len(row) and norm(row[i + 1].text) in ("ه", "ah"):
            raw += " " + row[i + 1].text
        if date_info(raw)[0] != "ambiguous":
            found.append((w, raw))
    return found


def metadata_line(text):
    return bool(
        re.match(
            r"^(?:page|pagina|seite|table|tableau|tabla|tabela|figure|figura|chart|graphique|code|isbn|issn|web report|جدول|صفحة|شكل|رمز)\s*(?:no\.?|nº|رقم)?\s*[:.#-]?\s*\d+|^(?:copyright|©|source:|المصدر:|footnote|nota:)",
            terms(text).strip(),
        )
    )


def interpret(words, page, method, turns=0, previous=None):
    """Align counts with header anchors. Never sum columns or fill a missing slot."""
    if not words:
        return [], None
    for _ in range(turns):
        words = [w.turn() for w in words]
    rows = lines(words)
    height = median(w.h for w in words)
    evidence = {}
    continuation = None

    def add(w, idx, header, area, year, token, reason, origin, context=""):
        raw = w.text.rstrip(",،.;")
        if metadata_line(area):
            return
        if w in evidence or not re.fullmatch(
            r"(?:\d+|\d{1,3}(?:[,٬]\d{3})+)", norm(raw)
        ):
            return
        calendar, year_number = date_info(year)
        if year and not calendar:
            calendar = "ambiguous"
        title = phrase(rows[origin]) if origin >= 0 else previous["title"]
        owner = owners(header) or owners(context)
        record = {
            "page": page,
            "row": idx + 1,
            "column": rows[idx].index(w) + 1,
            "table": f"{page}.{origin + 1}",
            "header": header,
            "area": area,
            "raw_year": year,
            "raw": raw,
            "original_token": w.text,
            "method": method,
            "ai": False,
            "detected_calendar": calendar or "unknown",
            "observed_year": year_number,
            "publication_date_label": publication,
            "calendar_explicit": bool(year),
            "aggregation": "forbidden until scope and duplicate review",
            "ownership": owner,
            "unit": "hospitals",
            "scope": scope(area or header),
            "title": title,
            "section": context,
            "label_box": box([w for w in rows[idx] if area and w.text in area], turns)
            if area
            else None,
            "rule": reason,
            "confidence": w.confidence,
            "cell_box": box([w], turns),
            "row_box": box(rows[idx], turns),
            "header_box": box([token], turns) if token else None,
            "orientation_ccw": turns * 90,
            "warnings": ["Review definition, alignment, scope and dates before use"],
        }
        evidence[w] = (record, origin, idx)

    timeline = []
    inherited = None
    columns = []
    if previous:
        columns = previous["columns"]
    section = ""
    single = ""
    publication = ""
    for i, row in enumerate(rows):
        text = phrase(row)
        t = terms(text)
        dates = year_cells(row)
        if method == "ocr-ppocr" and columns and not dates:
            # In an explicitly headed year column keep ambiguous years as
            # evidence. A dash in the scan is not proof of a Hijri marker.
            origin = columns[0][0]
            anchors = [
                v
                for v in rows[origin]
                if terms(v.text) in ("السنة", "year", "annee", "ano")
            ]
            if len(anchors) == 1:
                dates = [
                    (w, w.text)
                    for w in row
                    if abs(w.cx - anchors[0].cx) < height * 2
                    and re.fullmatch(r"[-– ]*1[34]\d{2}", norm(w.text))
                ]
        if PUB.search(t):
            publication = dates[0][1] if len(dates) == 1 else ""
            timeline = []
            single = ""
            continue
        if FOOT.search(t):
            timeline = []
            columns = []
            inherited = None
            single = ""
            section = ""
            continue
        if re.match(r"^(table(?:au)?|tabela|جدول)\b", t) and not any(
            number(w) for w in row
        ):
            inherited = None
            columns = []
            timeline = []
            section = text
            single = ""
        if (
            dates
            and not PUB.search(t)
            and not exclude_date(t)
            and (
                len(row) <= len(dates) + 3
                or re.search("year|annee|ano|عام|السنة|السنه|indicator", t)
                or len(dates) >= 3
            )
        ):
            if len(dates) >= 2:
                timeline = dates
            elif not re.search(r"\b(?:to|in|en)\b", t) and (
                len(row) < 6 or re.search("annee|year|ano|عام", t)
            ):
                single = dates[0][1]
        # A sibling column (e.g. specialized hospitals) cannot set ownership
        # for all columns. Only inherit from a section or table caption.
        if (
            owners(text)
            and HOSP.search(t)
            and re.search(
                r"\b(?:table|tabela|tableau|sector|secteur|setor)\b|جدول|قطاع", t
            )
        ):
            section = text
        numeric = [w for w in row if number(w)]
        if not numeric and re.search("secteur|sector|قطاع|tableau", t) and owners(text):
            section = text
        hospitals = [w for w in row if HOSP.search(terms(w.text))]
        # Column headings are followed by aligned numbers, even when the title
        # spans a second line or there are shaded/borderless headers.
        if (
            hospitals
            and not numeric
            and len(row) <= 16
            and (
                len(row) <= 7
                or len(hospitals) > 1
                or re.search("district|region|city|area|province|ville|محافظ", t)
            )
            and not re.search(
                r"figure|graph|[.!?]$|\b(?:etablissements|number of|nombre de)\b", t
            )
        ):
            if columns and (columns[0][0] < 0 or i - columns[0][0] > 4):
                columns = []
            for token in hospitals:
                x = token.cx
                neighbours = [
                    w for w in row if abs(w.cx - x) < max(token.w * 0.8, height * 3)
                ]
                if indicator(phrase(neighbours)) != "hospital":
                    continue
                if any(abs(x - c[1]) < height * 2 for c in columns):
                    continue
                columns.append((i, x, token.text, token))
        if columns and not numeric and not hospitals:
            for col in columns.copy():
                origin, x, head, token = col
                if origin >= 0 and i > origin:
                    local = phrase(
                        [
                            w
                            for w in row
                            if abs(w.cx - x) < max(height * 1.9, token.w * 0.6)
                        ]
                    )
                    if indicator(local) not in ("unknown", "hospital"):
                        columns.remove(col)
        # Count rows under a year strip, including indented ownership subrows.
        for token in hospitals:
            k = row.index(token)
            start = max([j + 1 for j in range(k) if number(row[j])] or [0])
            after = row[k + 1 :]
            if i + 1 < len(rows) and re.search(r"etablissements hospitaliers", t):
                next_row = rows[i + 1]
                for n, v in enumerate(next_row):
                    if re.search(r"nombre total de$", terms(phrase(next_row[:n]))):
                        add(v, i + 1, text, "", "", token, "wrapped total", i)
            if (
                numeric
                and len(row) < 20
                and indicator(text) not in ("hospital", "unknown")
            ):
                inherited = None

            nums = []
            for w in after:
                if number(w):
                    nums.append(w)
                elif nums:
                    break
            if nums:
                first = row.index(nums[0])
                # Do not carry labels in an adjacent panel into this panel.
                for j in range(start, k):
                    if row[j + 1].x - row[j].x - row[j].w > height * 2.5:
                        start = j + 1
                header = phrase(row[start:first])
                if (
                    indicator(header) == "hospital"
                    and not PUB.search(terms(header))
                    and not re.search(
                        r"\b(?:figure|tableau|chart|table)\b", terms(header)
                    )
                    and not (
                        norm(token.text) == "hospital"
                        and any(
                            w.text.isalpha()
                            and indicator(w.text) == "unknown"
                            and not owners(w.text)
                            for w in row[k + 1 : first]
                        )
                    )
                ):
                    if re.search("reache[ds]|amounted|بلغ", terms(header)):
                        if (
                            dates
                            and dates[0][0] != nums[0]
                            and dates[0][0].cx > nums[0].cx
                            and not re.search(
                                EXCLUDE["rate"],
                                terms(
                                    phrase(
                                        row[row.index(nums[0]) : row.index(dates[0][0])]
                                    )
                                ),
                            )
                        ):
                            add(
                                nums[0],
                                i,
                                header,
                                "",
                                dates[0][1],
                                token,
                                "statement",
                                i,
                            )
                    elif timeline and len(phrase(row[k:first])) < 45:
                        matched = align(nums, timeline, height)
                        if len(matched) >= 2 and len(header.split()) <= 12:
                            inherited = (i, header, token)
                            for w, date in matched:
                                add(
                                    w,
                                    i,
                                    header,
                                    "",
                                    date,
                                    token,
                                    "year strip",
                                    i,
                                    section,
                                )
                    elif (
                        len(nums) == 1
                        and not dates
                        and len(row) <= 7
                        and indicator(text) == "hospital"
                    ):
                        add(
                            nums[0],
                            i,
                            header,
                            "",
                            single,
                            token,
                            "labelled count",
                            i,
                            section,
                        )
            # Explicit count + hospital noun, including wrapped prose.
            before = row[k - 1] if k else None
            if (
                before
                and number(before)
                and not DATE.fullmatch(norm(before.text))
                and not re.search(r"beds|lits|leitos", terms(phrase(after[:1])))
            ) and norm(token.text) in ("eph", "ehu", "chu"):
                # A dated parenthetical breakdown can wrap across lines.
                # Never carry that year into a following sentence or sector.
                date = ""
                if i and k == 1 and ")" in text and "(" not in text:
                    prior = phrase(rows[i - 1])
                    match = re.search(
                        r"\b(?:compte en|counted in) ((?:19|20)\d{2}),[^.()]*\((?:dont|including) [^().]*$",
                        terms(prior),
                    )
                    if match and not re.search(
                        r"\b(?:19|20)\d{2}\b", text.split(")")[0]
                    ):
                        date = match[1]
                add(before, i, token.text, "", date, token, "facility acronym", i)
                if date and before in evidence:
                    evidence[before][0]["date_context"] = prior
            if (
                k == 1
                and i
                and re.fullmatch("etablissements", norm(row[0].text))
                and re.match("hospitaliers", norm(token.text))
            ):
                prev = rows[i - 1]
                if number(prev[-1]) and owners(phrase(prev[-5:])):
                    add(
                        prev[-1],
                        i - 1,
                        phrase(row[:2]),
                        "",
                        "",
                        token,
                        "wrapped statement",
                        i - 1,
                        phrase(prev[-5:]),
                    )
            # Independent of a year header, a strongly labelled count row can
            # still be inspected. Never assign a date across a damaged header.
            if (
                method.startswith("ocr")
                and len(nums) >= 2
                and not timeline
                and indicator(text) == "hospital"
                and len(row[:first]) <= 6
                and re.fullmatch(
                    r"(?:no[.]? of |number of |nombre de |total )?(?:hospitals|hopitaux|hospitais)(?: [^a-z]+)?",
                    terms(phrase(row[:first])).strip(),
                )
                and not any(DATE.fullmatch(norm(w.text)) for w in nums)
            ):
                inherited = (i, header, token)
                for w in nums:
                    add(w, i, header, "", "", token, "unresolved header", i)
        if inherited and numeric and not hospitals:
            label = phrase(row[: row.index(numeric[0])])
            if (
                owners(label)
                and indicator(label) == "unknown"
                and i - inherited[0] <= 6
            ):
                assignments = align(numeric, timeline, height)
                if (
                    not timeline
                    and method.startswith("ocr")
                    and len(numeric) > 1
                    and indicator(text) == "unknown"
                ):
                    assignments = [
                        (w, "") for w in numeric if not DATE.fullmatch(norm(w.text))
                    ]
                for w, date in assignments:
                    add(
                        w,
                        i,
                        inherited[1] + " " + label,
                        "",
                        date,
                        inherited[2],
                        "ownership",
                        inherited[0],
                    )
            elif label:
                inherited = None
        if not numeric or hospitals or len(dates) > 1:
            continue
        if inherited and not hospitals and not owners(text) and numeric:
            inherited = None
        for origin, x, head, token in list(columns):
            if origin == -1 and i > 1 and not evidence:
                columns = []
                break
            if (
                origin >= 0
                and i - origin <= 2
                and any(
                    indicator(w.text) not in ("unknown", "hospital")
                    for w in row
                    if abs(w.cx - x) < height * 2
                )
            ):
                columns.remove((origin, x, head, token))
                continue
            limit = min(
                [abs(other[1] - x) * 0.55 for other in columns if other[1] != x]
                + [max(550, height * 4)]
            )
            nearby = [
                w
                for w in numeric
                if abs(w.cx - x) < limit and w not in [d[0] for d in dates]
            ]
            if len(nearby) > 1:
                nearby.sort(key=lambda word: abs(word.cx - x))
                if abs(nearby[0].cx - x) * 1.6 < abs(nearby[1].cx - x):
                    nearby = nearby[:1]
            if len(nearby) != 1:
                continue
            w = nearby[0]
            area = phrase(row[: row.index(numeric[0])])
            if not area and not dates:
                area = phrase(row[row.index(numeric[-1]) + 1 :])
            if not area and not dates:
                continue
            if (
                len(area.split()) > 8
                or (len(row) > 16 and not TOTAL.search(terms(area)))
                or re.search(r"figure|graph", t)
            ):
                continue
            if (
                len(numeric) < 2
                and not dates
                and len(columns) == 1
                and not TOTAL.search(terms(area))
                and not re.search(
                    "city|region|district|area|ville|gouvernorat|محافظ",
                    terms(phrase(rows[max(0, origin)])),
                )
            ):
                continue
            if indicator(area) != "unknown" or (
                len(columns) == 1
                and len(numeric) < 3
                and indicator(text) not in ("unknown", "hospital", "beds")
            ):
                continue
            if origin == -1 and previous["width"] != len(numeric):
                continue
            if origin >= 0:
                parts = [
                    v
                    for r in rows[max(0, origin - 1) : min(i, origin + 2)]
                    for v in r
                    if abs(v.cx - x) < height * 2.6 and not number(v)
                ]
                head = phrase(parts) or head
                if indicator(head) != "hospital":
                    continue
            add(
                w,
                i,
                head,
                area,
                dates[0][1] if len(dates) == 1 else single,
                token,
                "column" if origin >= 0 else "continuation",
                origin,
                section,
            )
    result = []
    bounds = {}
    for record, origin, i in evidence.values():
        key = record["table"]
        a, b = bounds.get(key, (max(0, origin), i))
        bounds[key] = (min(a, i), max(b, i))
    boxes = {
        k: box([w for row in rows[a : b + 1] for w in row], turns)
        for k, (a, b) in bounds.items()
    }
    seen = {}
    for record, origin, i in evidence.values():
        if record["area"] or record["raw_year"]:
            key = (
                terms(record["header"]),
                terms(record["area"]),
                record["raw_year"],
                tuple(record["ownership"]),
            )
            if key in seen:
                prev = seen[key]
                flag = (
                    "possible duplicate"
                    if prev["raw"] == record["raw"]
                    else "conflicting readings"
                )
                for item in (record, prev):
                    if flag not in item["warnings"]:
                        item["warnings"].append(flag)
            seen[key] = record
        record["table_box"] = boxes[record["table"]]
        result.append(record)
        if (
            columns
            and record["rule"] in ("column", "continuation")
            and i >= len(rows) - 2
        ):
            continuation = {
                "columns": [(-1, x, h, None) for _, x, h, _ in columns],
                "width": sum(map(number, rows[i])),
                "title": record["title"],
            }
    return result, continuation


def exclude_date(t):
    return bool(re.search(r"\d{4}\s+(?:to|الى|a)\s+\d{4}", t))


def align(nums, dates, height):
    matches = {}
    for w in nums:
        if not dates:
            break
        d, raw = min(dates, key=lambda pair: abs(pair[0].cx - w.cx))
        if abs(d.cx - w.cx) < max(height * 1.7, d.w * 0.75):
            if d in matches:
                return []
            matches[d] = (w, raw)
    return list(matches.values())
