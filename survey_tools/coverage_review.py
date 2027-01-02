"""Offline multilingual lead extraction. Never promote keywords or OCR to observations."""

import csv
import json
import re
from html.parser import HTMLParser
from xml.parsers import expat

from .geo_catalog import folded
from .global_check import tables
from .health_validation import run_tool

TERMS = {
    "schools":"school|مدرسة|مدارس|école|escuela|escola|sekolah|学校",
    "universities":"university|universities|universit|جامعة|جامعات|universidad|大学",
    "public_universities":"public universit|government universit|جامعات حكومية|universiti awam",
    "private_universities":"private universit|جامعات خاصة|universidades privadas",
    "museums":"museum|musée|museo|متحف|متاحف|müze",
    "archaeological_sites":"archaeological site|archeological site|sitio arqueológico|مواقع أثرية|موقع أثري|arkeolojik sit",
    "hospitals": "hospital|hôpital|hôpitaux|ospedale|ospedali|krankenhaus|krankenhäuser|مستشفى|مستشفيات|医院|病院|rumah sakit",
    "university_hospitals": "university hospital|teaching hospital|universitário|universitaire|جامعي|大学病院|大学附属医院",
    "clinics": "clinic|clinique|clínica|klinik|عيادة|门诊",
    "pharmacies": "pharmac|farmaci|farmácia|apotheke|صيدلي|药房",
    "medical_laboratories": "laborator|laboratoire|مختبر|实验室",
    "health_centers": "health cent|centro de saúde|centro de salud|centre de santé|مركز صحي|卫生服务中心",
    "emergency_departments": "emergency department|urgencias|urgences|طوارئ|急诊",
    "ambulance_stations": "ambulance station|ambulanzstation|إسعاف|救护站",
    "beds": "beds|camas|lits|betten|letti|أسرة|床位",
    "icu_beds": "intensive care|réanimation|icu|uci|عناية مركزة|重症",
    "doctors": "physician|doctor|médecin|médico|ärzte|medici|أطباء|医师",
    "nurses": "nurse|infirmier|enfermer|enfermeir|تمريض|护士",
    "midwives": "midwi|sage-femme|parteira|قابلات|助产",
}


def normalize(text):
    return (
        folded(text.replace("ـ", ""))
        .replace("ى", "ي")
        .translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
    )


KEYS = {
    metric: tuple(normalize(t) for t in words.split("|"))
    for metric, words in TERMS.items()
}


def labels(text):
    text = normalize(text)
    return [name for name, words in KEYS.items() if any(w in text for w in words)]


class Table(HTMLParser):
    def __init__(self):
        super().__init__()
        self.current = None
        self.rows = []

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.current = []

    def handle_data(self, text):
        if self.current is not None:
            self.current.append(text)

    def handle_endtag(self, tag):
        if tag == "tr" and self.current is not None:
            self.rows.append(" ".join(self.current))
            self.current = None


def xml_lines(path):
    parser = expat.ParserCreate()
    parts = []
    rows = []

    def reject(*args):
        raise ValueError("DTD not accepted")

    def start(tag, attrs):
        parts.extend([tag, *attrs.keys(), *attrs.values()])

    def end(tag):
        if parts:
            rows.append(" ".join(parts))
            parts.clear()

    parser.StartDoctypeDeclHandler = reject
    parser.StartElementHandler = start
    parser.CharacterDataHandler = parts.append
    parser.EndElementHandler = end
    with path.open("rb") as stream:
        parser.ParseFile(stream)
    return rows


def lines(path, check, language):
    path = path.resolve(strict=True)
    if not path.is_file() or path.stat().st_size > 16 * 1024**2:
        raise ValueError("Expected a local extract up to 16 MiB")
    suffix = path.suffix.lower()
    if suffix == ".xlsx":
        for row in tables(path, check):
            yield str(row)
    elif suffix == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as stream:
            for row in csv.reader(stream):
                yield " ".join(row)
    elif suffix in (".json", ".geojson"):
        obj = json.loads(path.read_bytes())
        rows = (
            obj
            if isinstance(obj, list)
            else obj.get("features", obj.get("value", [obj]))
        )
        for row in rows:
            yield str(row.get("properties", row.get("attributes", row)))
    elif suffix in (".xml", ".sdmx", ".gml"):
        yield from xml_lines(path)
    elif suffix in (".html", ".htm"):
        table = Table()
        table.feed(path.read_text(encoding="utf8"))
        yield from table.rows
    elif suffix == ".gpkg":
        from osgeo import ogr

        db = ogr.GetDriverByName("GPKG").Open(str(path), 0)
        if db is None:
            raise ValueError("Unreadable GeoPackage")
        for layer in db:
            for feature in layer:
                yield str(feature.items())
    elif suffix == ".pdf":
        yield from run_tool("pdftotext", "-layout", str(path), "-").splitlines()
    elif suffix in (".jpg", ".png", ".tif", ".tiff") and re.fullmatch(
        "[a-z]{3}([+][a-z]{3})*", language
    ):
        yield from run_tool(
            "tesseract", str(path), "stdout", "-l", language
        ).splitlines()
    else:
        raise ValueError("Unsupported source format or OCR language")


def leads(path, check, language="eng"):
    for i, line in enumerate(lines(path, check, language), 1):
        check()
        hits = labels(line)
        if hits:
            yield {
                "record": i,
                "indicators": hits,
                "text": line[:1024],
                "status": "manual review only",
            }
