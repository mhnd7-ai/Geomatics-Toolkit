"""Bounded local table readers for hospital evidence. No network or workbook execution."""

import csv
import re
from html.parser import HTMLParser
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from .geo_store import extract, filehash
from .health_validation import run_tool
from .hospital_tables import LIMIT, rows
from .service_publications import _parse_xml


class Tables(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tables = []
        self.active = False
        self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            if self.active:
                raise ValueError("Nested HTML table")
            self.tables.append([])
            self.active = True
        if not self.active:
            return
        if tag == "tr":
            self.tables[-1].append([])
        if tag in ("td", "th"):
            if any(k in ("rowspan", "colspan") and v != "1" for k, v in attrs):
                raise ValueError("Flatten merged headers before importing")
            self.cell = []

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag == "table":
            self.active = False
        if tag in ("td", "th") and self.active and self.cell is not None:
            if not self.tables[-1]:
                raise ValueError("HTML cell outside row")
            self.tables[-1][-1].append("".join(self.cell).strip())
            self.cell = None


def sheets(path, check):
    with ZipFile(path) as book:
        names = book.namelist()
        if (
            len(names) > 512
            or len(set(names)) != len(names)
            or sum(x.file_size for x in book.infolist()) > 4 * LIMIT
        ):
            raise ValueError("Unsafe workbook")
        strings = []
        if "xl/sharedStrings.xml" in names:
            strings = [
                "".join(t.text or "" for t in s.iter("t"))
                for s in _parse_xml(book.read("xl/sharedStrings.xml"))
            ]
        for name in sorted(names):
            if not re.fullmatch(r"xl/worksheets/sheet\d+.xml", name):
                continue
            sheet = _parse_xml(book.read(name))
            for i, row in enumerate(sheet.iter("row"), 1):
                check()
                values = {}
                for cell in row.findall("c"):
                    match = re.fullmatch(r"([A-Z]{1,3})[1-9][0-9]*", cell.get("r", ""))
                    if not match or cell.find("f") is not None:
                        raise ValueError("Formula or invalid reference")
                    col = 0
                    for letter in match[1]:
                        col = col * 26 + ord(letter) - 64
                    if col > 512 or col in values:
                        raise ValueError("Invalid worksheet column")
                    v = cell.findtext("v")
                    t = cell.get("t", "n")
                    if t == "s":
                        if not v or not v.isdecimal() or int(v) >= len(strings):
                            raise ValueError("Bad string index")
                        v = strings[int(v)]
                    elif t == "inlineStr":
                        v = "".join(x.text or "" for x in cell.iter("t"))
                    elif t not in ("n", "str"):
                        v = None
                    values[col] = v
                if values:
                    yield (
                        name,
                        int(row.get("r", i)),
                        [values.get(j) for j in range(1, max(values) + 1)],
                    )


def vector(path, kind, check):
    from osgeo import gdal

    driver = {"shp": "ESRI Shapefile", "gpkg": "GPKG", "xls": "XLS"}[kind]
    ds = gdal.OpenEx(
        str(path.resolve()), gdal.OF_VECTOR | gdal.OF_READONLY, allowed_drivers=[driver]
    )
    if ds is None:
        raise ValueError("Unavailable GDAL driver or unreadable " + driver)
    try:
        for i in range(ds.GetLayerCount()):
            layer = ds.GetLayer(i)
            for j, f in enumerate(layer, 1):
                check()
                record = f.items()
                yield layer.GetName(), j, record
    finally:
        ds = None


def pdf(path, check, pages, ocr, language):
    info = run_tool("pdfinfo", str(path))
    total = re.search(r"(?m)^Pages:\s*(\d+)", info)
    if not total:
        raise ValueError("Cannot determine PDF length")
    size = int(total[1])
    numbers = range(1, size + 1) if pages is None else sorted(set(pages))
    if (
        not numbers
        or len(numbers) > 500
        or any(type(n) != int or n < 1 or n > size for n in numbers)
    ):
        raise ValueError("Select up to 500 valid PDF pages")
    if not re.fullmatch("[a-zA-Z_]+(?:[+][a-zA-Z_]+)*", language):
        raise ValueError("Invalid OCR languages")

    # Try to use new OCR engine for "enhanced" mode
    # "enhanced_precomputed" means candidates were already extracted in hospital_extract.py
    if ocr == "enhanced":
        try:
            from .ocr_engine import OCREngine, PreprocessingStrategy
            engine = OCREngine(languages=language)
            engine.set_check_function(check)
            for result in engine.process_pdf(path, pages=numbers, ocr_mode="always"):
                check()
                yield result.page, result.engine, result.lines, result.words, result.tables
        except (ImportError, RuntimeError) as e:
            # Fall back to legacy OCR
            pass
    elif ocr == "enhanced_precomputed":
        # Skip enhanced OCR processing - candidates were pre-computed
        # Fall through to legacy OCR for any pages not covered by pre-computed candidates
        pass

    with TemporaryDirectory() as tmp:
        prefix = Path(tmp) / "page"
        for n in numbers:
            check()
            args = ["-f", str(n), "-l", str(n)]
            text = (
                run_tool("pdftotext", *args, "-layout", str(path), "-")
                if ocr != "always"
                else ""
            )
            if ocr == "always" or (
                ocr == "auto"
                and (
                    len(re.findall(r"\d", text)) < 3
                    or not any(c.isalpha() for c in text)
                )
            ):
                if not set(language.split("+")) <= set(
                    run_tool("tesseract", "--list-langs").splitlines()
                ):
                    raise ValueError("Requested Tesseract language unavailable")
                run_tool(
                    "pdftoppm",
                    *args,
                    "-singlefile",
                    "-scale-to",
                    "2800",
                    "-png",
                    str(path),
                    str(prefix),
                )
                modes = ["6", "4"]
                if "thresholding_method" in run_tool("tesseract", "--print-parameters"):
                    modes.append("adaptive")
                for mode in modes:
                    check()
                    options = (
                        ["6", "-c", "thresholding_method=2"]
                        if mode == "adaptive"
                        else [mode]
                    )
                    yield (
                        n,
                        "ocr-" + mode,
                        run_tool(
                            "tesseract",
                            str(prefix) + ".png",
                            "stdout",
                            "-l",
                            language,
                            "--psm",
                            *options,
                            "-c",
                            "preserve_interword_spaces=1",
                        ),
                    )
            else:
                yield n, "pdf-text", text


def read(path, kind, check):
    if kind == "xlsx":
        yield from sheets(path, check)
    elif kind in ("xls", "gpkg", "shp"):
        yield from vector(path, kind, check)
    elif kind in ("htm", "html"):
        if path.stat().st_size > LIMIT:
            raise ValueError("HTML size limit")
        parser = Tables()
        parser.feed(path.read_text(encoding="utf-8-sig"))
        for table, records in enumerate(parser.tables, 1):
            for n, cells in enumerate(records, 1):
                yield table, n, cells
    elif kind in ("csv", "sdmx-csv"):
        with path.open(encoding="utf-8-sig", newline="") as stream:
            sample = stream.read(4096)
            stream.seek(0)
            delimiter = max(",;\t", key=lambda c: sample.split("\n", 1)[0].count(c))
            for n, cells in enumerate(
                csv.reader(stream, delimiter=delimiter, strict=True), 1
            ):
                yield 1, n, cells
    elif kind in ("json", "rest", "xml", "sdmx", "arcgis", "geojson", "ckan", "wfs"):
        for n, record in enumerate(rows(path, kind, check), 1):
            if not isinstance(record, dict):
                raise TypeError("Expected named fields")
            yield 1, n, record
    else:
        raise ValueError("Unsupported hospital document")


def documents(path, check):
    if path.suffix.lower() != ".zip":
        yield path, path.name
        return
    with TemporaryDirectory() as tmp:
        extract(path, Path(tmp), check, 64 * 1024**2, hospital_documents=True)
        for member in sorted(Path(tmp).rglob("*")):
            if member.is_file() and member.suffix.lower() in [
                ".shp",
                ".gpkg",
                ".geojson",
                ".json",
                ".xml",
                ".sdmx",
                ".html",
                ".htm",
                ".xls",
                ".xlsx",
                ".csv",
                ".pdf",
            ]:
                yield member, member.relative_to(tmp).as_posix()


def fingerprint(path, check):
    if not path.is_file() or not 0 < path.stat().st_size <= 64 * 1024**2:
        raise ValueError("Input must be 1 byte to 64 MiB")
    if path.suffix.lower() == ".shp":
        import hashlib

        digest = hashlib.sha256()
        for ext in ("shp", "dbf", "shx", "prj", "cpg"):
            sidecar = path.with_suffix("." + ext)
            if sidecar.is_file():
                digest.update((ext + filehash(sidecar, check)).encode("ascii"))
            elif ext in ("shp", "dbf", "shx"):
                raise ValueError("Incomplete Shapefile")
        return digest.hexdigest()
    return filehash(path, check)
