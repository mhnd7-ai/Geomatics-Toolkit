"""Bulk series with different denominators. Never reconstruct hospitals from beds."""

import csv
import html
import io
import json
import re
import zipfile
from datetime import date

from .global_check import EU
from .health_data import number

PAHO = "https://opendata.paho.org/sites/default/files/data/2026-10/paho-core-indicators-2026-20261023.zip"
ESTAT = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/hlth_rs_bdsrg2?lang=en&unit=NR"
SG = "https://www.moh.gov.sg/others/resources-and-statistics/health-facilities/"


def americas(path, check):
    labels = {
        "109": ("beds_all_settings", "Number of beds"),
        "440": ("icu_beds", "Number of ICU hospital beds"),
    }
    data = {}
    with zipfile.ZipFile(path) as archive:
        (item,) = archive.infolist()
        if (
            not item.filename.endswith(".csv")
            or item.file_size > 220_000_000
            or item.flag_bits & 1
        ):
            raise ValueError("Unexpected PAHO archive")
        with archive.open(item) as stream:
            for i, r in enumerate(
                csv.DictReader(
                    io.TextIOWrapper(stream, encoding="utf-8-sig", newline="")
                )
            ):
                if i % 1024 == 0:
                    check()
                key = r["indicator_id"]
                if (
                    key not in labels
                    or r["status"] != "0"
                    or r["public_private"] != "Both Public and Private Sector"
                ):
                    continue
                metric, label = labels[key]
                point = (r["country_code_iso3"], int(r["period_id"]))
                if r["label_en"] != label or point in data.setdefault(metric, {}):
                    raise ValueError("Ambiguous PAHO definition")
                data[metric][point] = number(int(r["val"]), True)
    if not data:
        raise ValueError("No PAHO indicators")
    return data


def eurostat(path):
    obj = json.loads(path.read_bytes())
    if (
        obj["source"] != "ESTAT"
        or obj["id"] != ["freq", "unit", "geo", "time"]
        or obj["label"] != "Available beds in hospitals by NUTS 2 region"
    ):
        raise ValueError("Unexpected hospital bed table")
    freq, unit, geo, time = [obj["dimension"][k]["category"] for k in obj["id"]]
    if freq["index"] != {"A": 0} or unit["index"] != {"NR": 0}:
        raise ValueError("Expected annual counts")
    for key, size in zip(obj["id"], obj["size"]):
        if sorted(obj["dimension"][key]["category"]["index"].values()) != list(
            range(size)
        ):
            raise ValueError("Invalid JSON-stat index")
    codes = {v: k for k, v in EU.items()}
    codes.update(
        CH="CHE", RS="SRB", TR="TUR", NO="NOR", IS="ISL", UK="GBR", ME="MNE", MK="MKD"
    )
    rows = []
    for area, i in geo["index"].items():
        if len(area) not in (2, 4) or area[:2] not in codes or area.endswith("ZZ"):
            continue
        for y, j in sorted(time["index"].items(), reverse=True):
            pos = str(i * len(time["index"]) + j)
            value = obj["value"].get(pos)
            if value is not None and int(y) <= date.today().year:
                rows.append(
                    {
                        "iso": codes[area[:2]],
                        "area": area,
                        "name": geo["label"][area],
                        "year": int(y),
                        "value": number(value, True),
                        "flag": obj.get("status", {}).get(pos, ""),
                    }
                )
                break
    if not rows:
        raise ValueError("Empty NUTS table")
    return rows


def singapore(path):
    if path.stat().st_size > 2_000_000:
        raise ValueError("Large MOH page")
    text = " ".join(
        html.unescape(re.sub("<[^>]+>", " ", path.read_text(encoding="utf8"))).split()
    )
    if "Hospitals 2023 2024 2025 Acute Hospitals" not in text:
        raise ValueError("Review Singapore columns")
    result = {}
    for name, label in (
        ("acute_hospitals", "Acute Hospitals 1"),
        ("psychiatric_hospitals", "Psychiatric Hospitals"),
        ("community_hospitals", "Community Hospitals"),
        ("pharmacies", "Pharmacies"),
    ):
        (count,) = re.findall(label + r" [0-9]+ [0-9]+ ([0-9]+) ► Public", text)
        result[name] = int(count)
    return result


PAHO_RELEASES="https://opendata.paho.org/en/core-indicators/download-dataset"


def release_links(path):
    if path.stat().st_size>2_000_000:
        raise ValueError("Unexpected PAHO index")
    urls=re.findall(r'href="(https://opendata[.]paho[.]org/sites/default/files/data/\d{4}-\d{2}/paho-core-indicators-\d{4}-(\d{8})[.]zip)"',path.read_text(encoding="utf8"))
    releases={}
    for url,stamp in urls:
        period=date(int(stamp[:4]),int(stamp[4:6]),int(stamp[6:]))
        if period<=date.today() and releases.setdefault(stamp,url)!=url:
            raise ValueError("Ambiguous release")
    if not releases:
        raise ValueError("Unknown PAHO table")
    return releases


def supplemental(load, put, audit, check):
    unicef = load("UNICEF", UNICEF, "unicef", deliveries)
    put("institutional_deliveries_pct", "UNICEF", unicef.get("series", {}))
    audit["excluded_unicef_conflicts"] = unicef.get("conflicts", [])
    audit["regional"].extend(
        load(
            "eHealth Africa via HDX",
            NIGERIA,
            "nga_facilities",
            lambda p: nigeria(p, check),
        )
    )
    releases=load("PAHO index",PAHO_RELEASES,"moh_directory",release_links)
    newest=max(releases,default="")
    route=releases[newest] if newest>"20261023" else PAHO
    table=load("PAHO",route,"zip",lambda p:americas(p,check))
    if not table and route!=PAHO:
        table=load("PAHO",PAHO,"zip",lambda p:americas(p,check))
        if table:
            audit["receipts"]["PAHO"].update(alternative=True,cache="prior edition")
    for metric, data in table.items():
        put(metric, "PAHO", data)
    for metric, value in load("Singapore MOH", SG, "moh_directory", singapore).items():
        put(metric, "Singapore MOH", {("SGP", 2025): value})
    audit["nuts"] = {}
    for row in load("Eurostat", ESTAT, "json", eurostat):
        iso, code = row["iso"], row["area"]
        audit["nuts"][code] = {"iso": iso, "name": row["name"], "flag": row["flag"]}
        if len(code) == 2:
            put(
                "available_hospital_beds",
                "Eurostat",
                {(iso, row["year"]): row["value"]},
            )
        else:
            audit["regional"].append(
                {
                    "iso": iso,
                    "area": code,
                    "indicator": "available_hospital_beds",
                    "year": row["year"],
                    "value": row["value"],
                    "source": "Eurostat",
                }
            )


UNICEF = "https://sdmx.data.unicef.org/ws/public/sdmxapi/rest/data/UNICEF,MNCH,1.0/.MNCH_INSTDEL.......?format=csv"
NIGERIA = (
    "https://data.humdata.org/dataset/3b4a119a-309c-4d3f-900f-18a1f6ca2dfa/resource/"
    "4658aa59-0554-4fac-8473-377da4b7a0e9/download/nigeriahealthfacilities.csv"
)


def deliveries(path):
    dimensions = (
        "SEX",
        "AGE",
        "AGE_AT_BIRTH",
        "WEALTH_QUINTILE",
        "RESIDENCE",
        "MOTHER_EDUCATION",
    )
    points = {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            iso = row["REF_AREA"]
            if len(iso) != 3 or any(row[k] != "_T" for k in dimensions):
                continue
            if (
                row["INDICATOR"] != "MNCH_INSTDEL"
                or row["UNIT_MEASURE"] != "PCNT"
                or row["UNIT_MULTIPLIER"] != "0"
                or row["SUB_SECTOR"] != "DELIVERY"
            ):
                raise ValueError("Unexpected UNICEF series")
            if (
                row["OBS_CONF"] != "F"
                or row["OBS_STATUS"] != "RP"
                or not row["OBS_VALUE"]
            ):
                continue
            value = number(float(row["OBS_VALUE"]))
            if value > 100:
                raise ValueError("Invalid percentage")
            point = (iso, int(row["TIME_PERIOD"]))
            points.setdefault(point, set()).add(value)
    if not points:
        raise ValueError("Missing UNICEF country data")
    return {
        "series": {
            key: next(iter(values))
            for key, values in points.items()
            if len(values) == 1
        },
        "conflicts": sorted(key for key, values in points.items() if len(values) > 1),
    }


def nigeria(path, check):
    from collections import Counter, defaultdict

    from .geo_store import filehash

    if (
        filehash(path, check)
        != "5d18a31c8a46053c5e7c5ed3d7138393b7ba6f9de9155bbf03c569f862659630"
    ):
        raise ValueError("Review changed HDX extract")
    seen = set()
    names = {}
    counts = defaultdict(Counter)
    metrics = {
        "Specialist Hospital": "specialist_hospital",
        "Teaching Hospital": "teaching_hospital",
        "General Hospital": "general_hospital",
        "Primary Health Center": "primary_health_center",
        "Pharmacy": "pharmacy",
        "Laboratory": "laboratory",
    }
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for i, row in enumerate(csv.DictReader(stream)):
            if i % 512 == 0:
                check()
            uid, code = row["global_id"], row["lga_code"]
            name = row["state_name"] + " / " + row["lga_name"]
            if (
                not uid
                or uid in seen
                or not code
                or names.setdefault(code, name) != name
            ):
                raise ValueError("Invalid facility or LGA key")
            seen.add(uid)
            counts[code]["facility_records"] += 1
            if row["functional_status"] == "Functional":
                counts[code]["marked_functional_records"] += 1
            if row["category"] in metrics:
                counts[code][metrics[row["category"]] + "_records"] += 1
    if len(seen) != 46146 or len(names) != 774:
        raise ValueError("Incomplete HDX snapshot")
    return [
        {
            "iso": "NGA",
            "area": code + " " + names[code],
            "indicator": metric,
            "year": None,
            "value": n,
            "source": "eHealth Africa via HDX",
        }
        for code, group in sorted(counts.items())
        for metric, n in group.items()
    ]
