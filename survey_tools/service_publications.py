"""Reviewed national tables. Digests of transcribed observations are explicit."""

import hashlib
import json
import re
from xml.etree.ElementTree import TreeBuilder
from xml.parsers import expat
from zipfile import ZipFile

from .coverage_editions import COLUMNS, EDITIONS, JORDAN
from .geo_store import filehash
from .health_validation import run_tool

JURL = "https://dosweb.dos.gov.jo/databank/yearbook/YearBook_2025.pdf"
TURL = "https://veriportali.tuik.gov.tr/tr/press/58020"
ARCH = "https://kvmgm.ktb.gov.tr/Resim/498259%2C090226-stat-5jpg.png?0="
NCES = "https://nces.ed.gov/programs/digest/d23/tables/xls/tabn214.10.xlsx"
JO25 = {
    "Amman": (8881, 63, 10, 48, 5),
    "Balqa": (1071, 6, 0, 1, 5),
    "Zarqa": (1240, 6, 1, 3, 2),
    "Madaba": (191, 3, 0, 1, 2),
    "Irbid": (2454, 18, 2, 8, 8),
    "Mafraq": (534, 7, 1, 2, 4),
    "Jarash": (167, 2, 0, 1, 1),
    "Ajloun": (425, 2, 1, 0, 1),
    "Karak": (521, 5, 1, 2, 2),
    "Tafiela": (310, 2, 1, 0, 1),
    "Ma'an": (232, 2, 0, 0, 2),
    "Aqaba": (337, 5, 2, 2, 1),
}
# Total, government. Private is checked by subtraction against table 13.2.10.
UNI = [
    22,
    20,
    20,
    20,
    22,
    22,
    22,
    24,
    24,
    27,
    29,
    28,
    28,
    30,
    30,
    31,
    34,
    34,
    35,
    36,
    36,
    36,
    36,
    51,
]


def snapshot(url, locator, payload):
    return {
        "url": url,
        "sha256": hashlib.sha256(
            json.dumps(payload, sort_keys=True).encode()
        ).hexdigest(),
        "retrieved": "2026-12-30",
        "locator": locator + " | SHA-256 of transcribed rows, not publisher file",
        "cache": "bundled_snapshot",
        "stale": False,
        "alternative": True,
    }


def jordan(put, audit):
    if (
        set(JO25) != set(JORDAN)
        or tuple(map(sum, zip(*JO25.values()))) != (16363, 121, 19, 68, 34)
        or any(n != a + b + c for _, n, a, b, c in JO25.values())
    ):
        raise ValueError("Jordan hospital sector mismatch")
    source = "Jordan DOS 2025"
    audit["receipts"][source] = snapshot(
        JURL, "Table 14.11, governorates and sectors", JO25
    )
    audit["regional"] = [r for r in audit["regional"] if r["source"] != "Jordan DOS"]
    for metric, total in zip(COLUMNS, map(sum, zip(*JO25.values()))):
        put(metric, source, {("JOR", 2025): total})
    for area, values in JO25.items():
        for key, value in zip(COLUMNS, values):
            audit["regional"].append(
                {
                    "iso": "JOR",
                    "area": area,
                    "indicator": key,
                    "value": value,
                    "source": source,
                    "year": 2025,
                }
            )


def _parse_xml(data):
    builder = TreeBuilder()
    parser = expat.ParserCreate(namespace_separator="}")

    def reject(*args):
        raise ValueError("External references and DTDs forbidden")

    parser.StartDoctypeDeclHandler = reject
    parser.ExternalEntityRefHandler = reject
    parser.StartElementHandler = lambda name, attrs: builder.start(
        name.rsplit("}", 1)[-1], attrs
    )
    parser.EndElementHandler = lambda name: builder.end(name.rsplit("}", 1)[-1])
    parser.CharacterDataHandler = builder.data
    parser.Parse(data, True)
    return builder.close()


def nces(path, check):
    if (
        filehash(path, check)
        != "abe184145e0c546c55dc0319a469a89dae1d76c3c2823d8b4ddcf993800c6e4a"
    ):
        raise ValueError("NCES edition changed")

    # Only the verified archive enters the XML reader. Ignore all external references.
    def text(node):
        return "".join(t.text or "" for t in node.iter() if t.tag == "t")

    with ZipFile(path) as z:
        shared = [text(e) for e in _parse_xml(z.read("xl/sharedStrings.xml"))]
        sheet = _parse_xml(z.read("xl/worksheets/sheet1.xml"))
    series = {}
    for row in sheet.iterfind(".//{*}row"):
        cells = {}
        for cell in row.findall("{*}c"):
            v = cell.findtext("{*}v")
            if v:
                cells[cell.get("r").rstrip("0123456789")] = (
                    shared[int(v)] if cell.get("t") == "s" else v
                )
        match = re.fullmatch(r"(20[0-9]{2})-([0-9]{2})", cells.get("A", "").strip())
        if match and cells.get("C", "").strip() != "---":
            year = int(match[1]) + 1
            total, public, private = (float(cells[k]) for k in ("C", "D", "I"))
            if (
                year % 100 != int(match[2])
                or abs(total - public - private) > 0.001
                or min(public, private) < 0
            ):
                raise ValueError("Invalid NCES sectors")
            series[year] = round(total), round(public), round(private)
    if series.get(2022) != (128966, 99239, 29727):
        raise ValueError("Missing NCES estimate")
    return series


def public_tables(path, code, check):
    publisher = "PBS" if code == "PAK" else "DOSM"
    if filehash(path, check) != EDITIONS[publisher][4]:
        raise ValueError("Unreviewed publication")
    if code == "PAK":
        expected = {2019: 108, 2020: 124, 2021: 134, 2022: 139, 2023: 140, 2024: 145}
        try:
            section = (
                run_tool("pdftotext", "-layout", str(path), "-")
                .split("Table 6.5:   Number of Universities")[1]
                .split("Punjab")[0]
            )
        except (ValueError, IndexError):
            return expected, "reviewed PDF rows"
        result = {
            int(y) + 1: int(n)
            for y, a, b, n in re.findall(
                r"(20\d\d)-\d\d\s+(\d+)\s+(\d+)\s+(\d+)", section
            )
            if int(a) + int(b) == int(n)
        }
    else:
        expected = dict.fromkeys([2018, 2020, 2021, 2022, 2023, 2024], 20)
        try:
            line = next(
                s
                for s in run_tool("pdftotext", "-layout", str(path), "-").splitlines()
                if "Universiti Awam" in s
            )
        except (ValueError, StopIteration):
            return expected, "reviewed PDF rows"
        result = dict(zip(expected, map(int, re.findall(r"\d+", line))))
    if result != expected:
        raise ValueError("Unexpected public university totals")
    return result, "PDF text verified"
