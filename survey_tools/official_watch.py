"""Watch international directories without trusting discovered links as download routes."""

import json
import re
from html.parser import HTMLParser
from urllib.parse import urlsplit

from .coverage_matrix import NAMES
from .facility_indicators import FIELDS
from .health_data import retrieve
from .stat_offices import INDIRECT, OFFICES

UN = "https://unstats.un.org/home/nso_sites/"
UIS = "https://api.uis.unesco.org/api/public/definitions/indicators"
WHO = "https://ghoapi.azureedge.net/api/Indicator"
ALIASES = {v: k for k, v in NAMES.items()}
ALIASES.update(
    {
        "Bolivia": "BOL",
        "Cote d’Ivoire": "CIV",
        "Czech Republic": "CZE",
        "Iran": "IRN",
        "Moldova": "MDA",
        "State of Palestine": "PSE",
        "Swaziland": "SWZ",
        "Syrian Arab Repblic": "SYR",
        "Timor Leste": "TLS",
        "Turkey": "TUR",
        "United Republic of Tanzania": "TZA",
        "Venezuela": "VEN",
    }
)


class Directory(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = {}
        self.country = None
        self.reading = False

    def handle_starttag(self, tag, attrs):
        attr = dict(attrs)
        if tag == "li":
            self.country = "" if attr.get("class") == "leaf" else None
            self.reading = False
        if tag == "strong" and self.country is not None:
            self.reading = True
        if tag == "a" and self.country:
            iso = ALIASES.get(" ".join(self.country.split()))
            url = attr.get("href", "").strip()
            p = urlsplit(url)
            if (
                iso
                and p.scheme in ("https", "http")
                and p.hostname
                and not p.username
                and not p.password
                and not re.search(r"[\s\\]", url)
                and len(url) <= 500
            ):
                self.links.setdefault(iso, set()).add(url)

    def handle_endtag(self, tag):
        if tag == "strong":
            self.reading = False
        if tag == "li":
            self.country = None
            self.reading = False

    def handle_data(self, data):
        if self.reading:
            self.country += data


def offices(path):
    parser = Directory()
    parser.feed(path.read_text(encoding="utf-8-sig"))
    parser.close()
    if len(parser.links) < 160 or not {"EGY", "USA", "IND"} <= parser.links.keys():
        raise ValueError("Directory incomplete or changed")
    return parser.links


def definitions(path, uis):
    data = json.loads(path.read_bytes())
    result = {}
    for r in data if uis else data["value"]:
        key, title = (
            (r["indicatorCode"], r["name"])
            if uis
            else (r["IndicatorCode"], r["IndicatorName"])
        )
        if key.startswith("SCHBSP.") if uis else "hospital" in title.casefold():
            if not re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", key) or not title:
                continue
            result[key] = {
                "title": title[:300],
                "state": "configured" if key in FIELDS else "review only",
                "update": r.get("lastDataUpdate"),
            }
    if ("SCHBSP.1.WELEC" if uis else "DEVICES00") not in result:
        raise ValueError("Missing catalogue anchor")
    return result


def watch(cache, audit, check):
    def load(tag, url, kind, parse):
        rows, receipt = retrieve(cache, [(url, kind, parse)], audit["failures"], check)
        if receipt:
            audit["receipts"][tag] = receipt
        return rows or {}

    links = load("UNSD directory", UN, "un_offices", offices)
    audit["official_catalogues"] = {
        "UIS": load("UIS definitions", UIS, "json", lambda p: definitions(p, True)),
        "WHO": load("WHO definitions", WHO, "json", lambda p: definitions(p, False)),
    }
    rows = []
    for r in audit["countries"]:
        check()
        iso = r["iso"]
        ref = OFFICES.get(iso) or INDIRECT.get(iso)
        candidates = sorted(links.get(iso, ()))
        status = "static office" if iso in OFFICES else "context only"
        if candidates:
            status = (
                "directory match"
                if ref in candidates
                else "directory change for review"
            )
        observed = [k for k, v in FIELDS.items() if r.get(v) is not None]
        rows.append(
            {
                "iso3": iso,
                "country": NAMES[iso],
                "reference": ref,
                "directory_candidates": " | ".join(candidates),
                "status": status,
                "observed_codes": " ".join(observed),
                "available": len(observed),
            }
        )
    audit["official_watch"] = rows
