"""Schema-bound aggregate readers. A matching file format alone never certifies a total."""

import csv
import json
import re
from datetime import date
from zipfile import ZipFile

from .coverage_matrix import NAMES
from .geo_store import filehash, safe_url
from .health_data import number
from .service_publications import _parse_xml

CATEGORIES = frozenset(
    (
        "total",
        "government",
        "private",
        "university",
        "military",
        "specialized",
        "charitable",
    )
)
LIMIT = 8 * 1024**2


def unique(pairs):
    result = {}
    for key, value in pairs:
        if not key or key in result:
            raise ValueError("Missing or duplicate field")
        result[key] = value
    return result


def workbook(path, check):
    """First physical worksheet, literal values only, no formulas or external references."""
    with ZipFile(path) as book:
        if (
            len(set(book.namelist())) != len(book.namelist())
            or len(book.namelist()) > 512
            or sum(i.file_size for i in book.infolist()) > 4 * LIMIT
        ):
            raise ValueError("Unsafe workbook")
        strings = []
        if "xl/sharedStrings.xml" in book.namelist():
            strings = [
                "".join(item.itertext())
                for item in _parse_xml(book.read("xl/sharedStrings.xml"))
            ]
        header = None
        for row in _parse_xml(book.read("xl/worksheets/sheet1.xml")).iter("row"):
            check()
            cells = {}
            for c in row.findall("c"):
                col = re.fullmatch(r"([A-Z]+)[1-9][0-9]*", c.get("r", ""))
                if not col or col[1] in cells or c.find("f") is not None:
                    raise ValueError("Invalid workbook cell")
                value = c.findtext("v")
                kind = c.get("t", "n")
                if kind == "inlineStr":
                    value = "".join(t.text or "" for t in c.iter("t"))
                elif kind == "s":
                    if not value or not value.isdecimal() or int(value) >= len(strings):
                        raise ValueError("Shared string reference")
                    value = strings[int(value)]
                elif kind not in {"n", "str"}:
                    raise ValueError("Unsupported workbook cell")
                cells[col[1]] = value
            if header is None:
                header = cells
                unique(zip(header.values(), header))
            elif cells:
                if not cells.keys() <= header.keys():
                    raise ValueError("Missing column name")
                yield {v: cells.get(k) for k, v in header.items()}


def rows(path, kind, check):
    if not 0 < path.stat().st_size <= LIMIT:
        raise ValueError("Invalid extract size")
    if kind == "xlsx":
        yield from workbook(path, check)
    elif kind in ("csv", "sdmx-csv"):
        with path.open(encoding="utf-8-sig", newline="") as f:
            reader = csv.reader(f, strict=True)
            names = next(reader, [])
            for record in reader:
                yield unique(zip(names, record, strict=True))
    elif kind in ("xml", "sdmx", "wfs"):
        doc = _parse_xml(path.read_bytes())
        if kind == "sdmx":
            # Structure-specific SDMX, attributes at series/observation level.
            for series in doc.iter("Series"):
                for obs in series.findall("Obs"):
                    yield unique([*series.attrib.items(), *obs.attrib.items()])
        elif kind == "wfs":
            members = [n for n in doc if n.tag in ("member", "featureMember")]
            if (
                doc.tag != "FeatureCollection"
                or doc.get("next")
                or doc.get("numberMatched") != str(len(members))
            ):
                raise ValueError("Incomplete WFS response")
            for member in members:
                if len(member) != 1:
                    raise ValueError("Ambiguous WFS member")
                yield unique((c.tag, c.text) for c in member[0] if not len(c))
        else:
            for row in doc.iter("row"):
                yield unique((c.tag, c.text) for c in row)
    else:
        data = json.loads(path.read_bytes(), object_pairs_hook=unique)
        if kind == "json" and isinstance(data, list):
            yield from data
            return
        if not isinstance(data, dict) or data.get("error") or data.get("next"):
            raise ValueError("Invalid envelope")
        if kind == "ckan":
            if data.get("success") is not True:
                raise ValueError("CKAN failure")
            data = data["result"]
            records = data["records"]
            count = data["total"]
        elif kind == "rest":
            records = data["results"]
            count = data["total_count"]
        elif kind in ("arcgis", "geojson"):
            if data.get("exceededTransferLimit") or (
                kind == "geojson" and data.get("type") != "FeatureCollection"
            ):
                raise ValueError("Invalid or truncated layer")
            records = [
                f["attributes" if kind == "arcgis" else "properties"]
                for f in data["features"]
            ]
            count = data.get("numberMatched", data.get("totalFeatures", len(records)))
        else:
            raise ValueError("Unsupported extract format")
        if type(count) is not int or count != len(records):
            raise ValueError("Partial response")
        yield from records


def candidates(path, kind, columns, categories, required, check):
    """Map explicitly reviewed field names. Each category stands alone, never add sectors."""
    if (
        set(columns) != {"iso3", "year", "category", "value"}
        or len(set(columns.values())) != 4
    ):
        raise ValueError("Ambiguous schema")
    seen = {}
    for row in rows(path, kind, check):
        check()
        if not isinstance(row, dict) or any(k not in row for k in required):
            raise ValueError("Invalid record")
        if any(row[k] != v for k, v in required.items()):
            continue
        iso, y, label, v = (
            row[columns[k]] for k in ("iso3", "year", "category", "value")
        )
        category = categories.get(label)
        if (
            iso not in NAMES
            or category not in CATEGORIES
            or not re.fullmatch("[0-9]{4}", str(y))
            or not 1900 <= int(y) <= date.today().year
        ):
            raise ValueError("Unreviewed series")
        if isinstance(v, str) and re.fullmatch("[0-9]+", v):
            v = int(v)
        key = (iso, int(y), category)
        if key in seen:
            raise ValueError("Duplicate hospital series")
        seen[key] = number(v, True)
    if not seen:
        raise ValueError("Empty extract")
    return seen


def retrieve(
    cache, url, kind, check, *, publisher, definition, columns, categories, required
):
    """Use the plugin HTTPS allowlist and cache. Only return review candidates."""
    safe_url(url)
    if not publisher.strip() or not definition.strip():
        raise ValueError("Missing definition or source")
    result = {}

    def parse(path):
        result.clear()
        result.update(candidates(path, kind, columns, categories, required, check))

    with cache.read_series(url, "hospital_table_" + kind, check, validate=parse) as (
        path,
        info,
    ):
        if filehash(path, check) != info["sha256"]:
            raise ValueError("Extract checksum mismatch")
        return [
            {
                "iso3": iso,
                "year": y,
                "category": c,
                "value": v,
                "source_url": url,
                "definition": definition,
                "publisher": publisher,
                "retrieved": info["retrieved"],
                "sha256": info["sha256"],
                "stale": info.get("stale", False),
                "status": "candidate only",
            }
            for (iso, y, c), v in result.items()
        ]
