"""Reviewed hospital observations and strict national table readers."""

import html
import re
from datetime import date

BR = "https://dadosabertos.ans.gov.br/FTP/PDA/caderno_de_informacao/2026/caderno_set26.html"
SG = "https://www.moh.gov.sg/others/resources-and-statistics/health-facilities/"
WORLD_BANK = "World Bank Tuvalu"
# Each entry includes a locator, definition and the mutually exclusive components.
TABLES = {
    "Panama INEC": (
        "PAN",
        "https://www.inec.gob.pa/archivos/P070554752026082511184901.pdf",
        "Cuadro 1, Hospitales. Hospital + centre + post counts checked against all facilities.",
        {2021: (62,), 2022: (62,), 2023: (62,), 2024: (61,), 2025: (62,)},
    ),
    "Liechtenstein AS": (
        "LIE",
        "https://www.statistikportal.li/statistikportal/publications/101-statistisches-jahrbuch/2026/01/1/101.2026.01.1_01_statistisches-jahrbuch-2026.pdf",
        "Statistisches Jahrbuch 2026 p.277, 6.2 Spitäler, excludes nursing homes.",
        {2024: (3,)},
    ),
    "Uganda MOH inventory": (
        "UGA",
        "https://library.health.go.ug/sites/default/files/resources/National%20Health%20Facility%20Master%20List%202018.pdf",
        "2018 historical inventory p.15. General, national referral, other referral and regional referral. Regional hospital subtotals only.",
        {2018: (163, 2, 3, 13)},
    ),
    "Kiribati KDP": (
        "KIR",
        "https://mfed.gov.ki/sites/default/files/2025-09/KDP%202024-2027_Launched_17.09.25_3.pdf",
        "KDP 2024–27 p.81. Tungaru Central, London Kiritimati, Betio and Southern Kiribati. 2025 publication snapshot.",
        {2025: (4,)},
    ),
    WORLD_BANK: (
        "TUV",
        "https://www.worldbank.org/en/results/2025/05/19/transforming-health-care-access-in-the-pacific-islands-with-world-bank-support",
        "19 May 2025 World Bank country description. Princess Margaret is the sole hospital. Publication snapshot.",
        {2025: (1,)},
    ),
    "Brazil ANS CNES": (
        "BRA",
        BR,
        "ANS Table 11 CNES/MS June 2026. General + specialized hospitals, all payers. Excludes emergency units.",
        {2026: (5548, 1062)},
    ),
    "Singapore hospital series": (
        "SGP",
        SG,
        "MOH Health Facilities. Acute + psychiatric + community hospitals. Derived count of facilities, not campuses.",
        {2023: (19, 1, 10), 2024: (20, 1, 10), 2025: (20, 1, 10)},
    ),
}
URLS = frozenset(entry[1] for entry in TABLES.values())


def page(path):
    if path.stat().st_size > 5_000_000:
        raise ValueError("Oversize hospital publication")
    raw = path.read_text(encoding="utf-8")
    return " ".join(html.unescape(re.sub("<[^>]+>", " ", raw)).split())


def brazil(path):
    text = page(path)
    header = "segundo tipo (Brasil - junho/2026) Total Atendem a planos privados"
    if text.count(header) != 1:
        raise ValueError("CNES period or table changed")
    table, end, _ = text.split(header)[1].partition("Fonte: CNES/MS - 06/2026.")
    if not end or len(table) > 1500:
        raise ValueError("Unknown CNES layout")
    rows = re.findall(r" ([0-9]{1,3}(?:[.][0-9]{3})*) 100% ", table)
    values = [int(x.replace(".", "")) for x in rows]
    if len(values) != 9 or sum(values[1:]) != values[0]:
        raise ValueError("Unbalanced CNES table")
    result = []
    for label in ("Hospital geral", "Hospital especializado"):
        (n,) = re.findall(label + r" ([0-9.]+) 100% ", table)
        result.append(int(n.replace(".", "")))
    return {2026: tuple(result)}


def singapore(path):
    text = page(path)
    ((years, body),) = re.findall(
        r"Hospitals ((?:20[0-9]{2} ){3})(Acute Hospitals .{1,900}?) Residential Long-Term Care Facilities",
        text,
    )
    years = list(map(int, years.split()))
    if (
        years != list(range(years[0], years[0] + 3))
        or not 2025 <= years[-1] <= date.today().year
    ):
        raise ValueError("Hospital periods changed")
    counts = []
    cells = r"([0-9-]+ [0-9-]+ [0-9-]+)"
    for label in ("Acute Hospitals 1", "Psychiatric Hospitals", "Community Hospitals"):
        pattern = label + " " + cells
        for sector in ("Public", "Not-for-Profit", "Private"):
            pattern += " ► " + sector + r"(?: [0-9])? " + cells
        (match,) = re.findall(pattern + r"(?= [A-Z]|$)", body)
        totals, *sectors = [
            [int(n) if n != "-" else 0 for n in row.split()] for row in match
        ]
        if totals != [sum(v) for v in zip(*sectors)] or min(totals) <= 0:
            raise ValueError("Hospital sector mismatch")
        counts.append(totals)
    return dict(zip(years, zip(*counts)))


READERS = {BR: brazil, SG: singapore}


def verify(name, rows):
    iso, _, _, baseline = TABLES[name]
    if not rows or any(
        len(parts) != len(next(iter(baseline.values())))
        or any(type(n) is not int or n <= 0 for n in parts)
        for parts in rows.values()
    ):
        raise ValueError("Invalid hospital components")
    if iso == "PAN":
        for y, total, centres, posts in (
            (2021, 755, 270, 423),
            (2022, 753, 272, 419),
            (2023, 778, 276, 440),
            (2024, 952, 295, 596),
            (2025, 777, 286, 429),
        ):
            if sum(rows[y]) + centres + posts != total:
                raise ValueError("Panama facility mismatch")
    if iso == "UGA" and sum(rows[2018]) != sum((69, 40, 33, 39)):
        raise ValueError("Uganda region mismatch")
    if any(rows[y] != baseline[y] for y in rows.keys() & baseline.keys()):
        raise ValueError("Published revision requires review")
    return rows


def integrate(include, load, put, audit):
    from .service_publications import snapshot

    for name, (iso, url, locator, baseline) in TABLES.items():
        if not include(name):
            continue
        rows = verify(name, baseline).copy()
        live = {}
        if url in READERS:

            def parse(path, key=name, reader=READERS[url]):
                return verify(key, reader(path))

            live = load(name, url, "official_page", parse)
        if live and not audit["receipts"][name].get("stale"):
            rows.update(live)
            audit["receipts"][name]["locator"] = locator
        else:
            audit["receipts"][name] = snapshot(url, locator, baseline)
        put(
            "hospitals", name, {(iso, year): sum(parts) for year, parts in rows.items()}
        )
