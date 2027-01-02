"""Scope-aware facility observations for Processing and automatic refresh."""

import csv
import hashlib
import json
import re
from collections import Counter

from .facility_discovery import MOE, malaysia
from .geo_store import filehash
from .health_data import retrieve

FILES = {
    "LKA": "https://data.humdata.org/dataset/4f6bd828-21de-403d-80e5-0c18b2d1ac46/resource/481d95c9-29fb-4432-bd02-a083fc527193/download/sri-lanka-school-geolocation-connectivity-data.csv",
    "HND": "https://data.humdata.org/dataset/87b5f205-e115-4664-8646-592ec921528b/resource/823fe9c2-7c11-4eab-9c5c-c9d3b84ff748/download/honduras-school-geolocation-connectivity-data.csv",
    "ZAF": "https://data.humdata.org/dataset/5ebc7891-fa40-4d0a-8210-30976436161b/resource/a21139d3-fa52-44a1-9e39-a24b6055a7d3/download/south-africa-school-geolocation-connectivity-data.csv",
    "BRA": "https://data.humdata.org/dataset/e7263e81-f153-4fc4-aea0-876d65e0e854/resource/89803e94-06bb-42ae-a7c1-ff3c15b8fee8/download/brazil-school-geolocation-connectivity-data.csv",
    "MEX": "https://data.humdata.org/dataset/ad3ede34-8314-4549-87e1-be8971df81a9/resource/5871ee31-4978-41df-88b5-ca7be6cb7207/download/mexico-school-geolocation-connectivity-data.csv",
    "DJI": "https://data.humdata.org/dataset/506010a5-289a-4a25-8547-c034dc02eae6/resource/a0a1147b-20be-4960-9748-e44de192a3a1/download/djibouti-school-geolocation-connectivity-data.csv",
    "ETH": "https://data.humdata.org/dataset/0eddd032-1b41-4620-8c37-c6ae5e2fee8e/resource/99f6a92f-b850-4b31-9cd5-2e7fa5b8bfd2/download/ethiopian-health-facilities.csv",
}

ZA = "https://www.education.gov.za/LinkClick.aspx?fileticket=RFeMphVi3kQ%3D&mid=1327&portalid=0&tabid=462"
ZA_HASH = "469ee026d9a55143c4150beb648a66ca8c85e87abda4e698ca78db1ff4e3f7ff"
PROVINCES = {
    "Eastern Cape": (4990, 305),
    "Free State": (915, 83),
    "Gauteng": (2068, 937),
    "KwaZulu-Natal": (5753, 277),
    "Limpopo": (3590, 233),
    "Mpumalanga": (1617, 137),
    "Northern Cape": (543, 46),
    "North West": (1436, 120),
    "Western Cape": (1469, 331),
}

GIGA = ("school_inventory_rows", "school_name_coordinate_keys", "school_repeat_rows")
ETH = (
    "approved_hospital_records",
    "pending_hospital_records",
    "approved_clinic_records",
    "approved_pharmacy_records",
    "approved_laboratory_records",
)
ZAF = ("ordinary_public_schools", "ordinary_independent_schools", "ordinary_schools")
MYS = ("government_primary_schools", "government_secondary_schools")
ROUTES = {"Malaysia MOE": ("MYS", " ".join(MYS)), "DBE ZA": ("ZAF", " ".join(ZAF))}
ROUTES.update(
    {
        "HDX inventory " + iso: (iso, " ".join(ETH if iso == "ETH" else GIGA))
        for iso in FILES
    }
)
CATALOGUE = "https://data.humdata.org/api/3/action/package_show?id="


def metadata(path, iso):
    from datetime import datetime

    doc = json.loads(path.read_bytes())
    item = doc["result"]
    url = FILES[iso]
    if (
        doc["success"] is not True
        or item["id"] != url.split("/")[4]
        or item["organization"]["name"] != ("3is" if iso == "ETH" else "giga")
        or item.get("archived")
        or item.get("private")
        or item["license_id"] not in ("cc-by", "cc-by-sa")
        or {g["name"] for g in item["groups"]} != {iso.lower()}
    ):
        raise ValueError("Review inventory ownership or scope")
    (resource,) = [
        r for r in item["resources"] if r["url"] == url and r["format"] == "CSV"
    ]
    size = resource["size"]
    if type(size) is not int or not 0 < size <= 50 * 1024**2:
        raise ValueError("Missing inventory size")
    stamp = resource["last_modified"].rstrip("Z")
    return {
        "size": size,
        "revision_date": datetime.fromisoformat(stamp).isoformat(),
        "license": item["license_title"],
        "period": item["dataset_date"],
    }


def schools(path, check):
    """Count matching keys, never infer an institution ID from a name or a pin."""
    seen = set()
    count = 0
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = csv.DictReader(f, strict=True)
        if sorted(rows.fieldnames or []) != sorted(
            ["school_name", "longitude", "latitude", "education_level", "connectivity"]
        ):
            raise ValueError("School schema changed")
        for count, r in enumerate(rows, 1):
            if count % 512 == 1:
                check()
            name = " ".join(r["school_name"].casefold().split())
            lat, lon = float(r["latitude"]), float(r["longitude"])
            if (
                None in r
                or not name
                or not -90 <= lat <= 90
                or not -180 <= lon <= 180
                or (lat, lon) == (0, 0)
                or r["connectivity"] not in ("Yes", "No", "Unknown")
            ):
                raise ValueError("Invalid school row")
            # Hash in memory only. No individual names or locations are exported.
            seen.add(hashlib.sha256(repr((name, lat, lon)).encode()).digest())
    if not count:
        raise ValueError("Empty inventory")
    return [("", dict(zip(GIGA, (count, len(seen), count - len(seen)))))]


def health(path, check):
    seen, areas = set(), {}
    kinds = {
        ("Hospital", "Approved"): ETH[0],
        ("Hospital", "Pending"): ETH[1],
        ("Clinic", "Approved"): ETH[2],
        ("Pharmacy", "Approved"): ETH[3],
        ("Laboratories", "Approved"): ETH[4],
    }
    with path.open(encoding="utf-8-sig", newline="") as f:
        for i, r in enumerate(csv.DictReader(f, strict=True)):
            if i % 512 == 0:
                check()
            uid, area = r["Id"].strip(), r["admin1Pcod"]
            if (
                not uid
                or uid in seen
                or not re.fullmatch("ET[0-9]{2}", area)
                or None in r
                or r["Status"] not in ("Approved", "Pending", "Denied")
            ):
                raise ValueError("Review registry ID, region or status")
            seen.add(uid)
            counts = areas.setdefault(area, Counter())
            metric = kinds.get((r["Type"], r["Status"]))
            if metric:
                counts[metric] += 1
    if not areas or not any(c[ETH[0]] for c in areas.values()):
        raise ValueError("No approved hospital records")
    return [("", dict(sum(areas.values(), Counter())))] + sorted(areas.items())


def ordinary(path, check):
    if filehash(path, check) != ZA_HASH:
        raise ValueError("Review South African publication")
    total = tuple(map(sum, zip(*PROVINCES.values())))
    if total != (22381, 2469):
        raise ValueError("Province totals disagree")
    return [
        (area, dict(zip(ZAF, (a, b, a + b))))
        for area, (a, b) in [("", total), *PROVINCES.items()]
    ]


def integrate(cache, audit, check, country="", metric=""):
    """Use one scoped collection path for scheduled jobs and Processing exports."""

    def read(source, url, kind, parse):
        data, info = retrieve(cache, [(url, kind, parse)], audit["failures"], check)
        if info:
            audit["receipts"][source] = info
        return data

    rows = audit["facility_counts"] = []
    for source, (iso, keys) in ROUTES.items():
        if (country and country != iso) or (metric and metric not in keys.split()):
            continue
        check()
        if source == "Malaysia MOE":
            if "government_schools" not in audit:
                audit["government_schools"] = (
                    read(source, MOE, "schools_csv", malaysia) or []
                )
            for item in audit["government_schools"]:
                state, district = item["state"], item["district"]
                area = "" if state == "Malaysia" else state
                level = "state/territory"
                if district != "All Districts":
                    level, area = "district", state + " / " + district
                key = "government_" + item["stage"] + "_schools"
                if not metric or key == metric:
                    rows.append(
                        (
                            iso,
                            source,
                            key,
                            item["government_schools"],
                            item["year"],
                            area,
                            level,
                        )
                    )
            continue
        if source == "DBE ZA":
            items = read(source, ZA, "health_pdf", lambda p: ordinary(p, check))
            if items:
                audit["receipts"][source]["locator"] = "School Realities 2024, Table 2"
            year, level = 2024, "province"
        else:
            url = FILES[iso]
            meta = read(
                source + " metadata",
                CATALOGUE + url.split("/")[4],
                "json",
                lambda p, code=iso: metadata(p, code),
            )
            if not meta:
                continue

            def parse(path, size=meta["size"], code=iso):
                if path.stat().st_size != size:
                    raise ValueError("Inventory differs from HDX metadata")
                return (health if code == "ETH" else schools)(path, check)

            items = read(source, url, "inventory_csv", parse)
            if items:
                receipt = audit["receipts"][source]
                receipt.update(meta)
                receipt["stale"] = (
                    receipt["stale"] or audit["receipts"][source + " metadata"]["stale"]
                )
                receipt["locator"] = "HDX reporting period " + meta["period"]
            year, level = None, "region"
        for area, values in items or []:
            for key, value in values.items():
                if not metric or metric == key:
                    rows.append((iso, source, key, value, year, area, level))


def inventory_points(cache, iso, check, report):
    """Only supported extracts. Giga IDs identify rows within one edition."""
    from .facility_sources import site

    def read(tag, url, kind, parser):
        result, receipt = retrieve(
            cache, [(url, kind, parser)], report["failures"], check
        )
        if receipt:
            report["receipts"][tag] = receipt
        return result

    url = FILES[iso]
    meta = read(
        "HDX metadata",
        CATALOGUE + url.split("/")[4],
        "json",
        lambda p: metadata(p, iso),
    )
    if not meta:
        return []

    def parse(path):
        if path.stat().st_size != meta["size"]:
            raise ValueError("Inventory size changed")
        (health if iso == "ETH" else schools)(path, check)
        edition = filehash(path, check)
        result = []
        kinds = {
            "Hospital": "hospital",
            "Clinic": "clinic",
            "Pharmacy": "pharmacy",
            "Laboratories": "laboratory",
            "Health Post": "health_post",
        }
        skipped = 0
        with path.open(encoding="utf-8-sig", newline="") as stream:
            for i, r in enumerate(csv.DictReader(stream, strict=True), 1):
                check()
                if iso == "ETH":
                    if r["Status"] != "Approved" or r["Type"] not in kinds:
                        continue
                    try:
                        row = site(
                            "ETH:" + r["Id"],
                            r["Name"],
                            kinds[r["Type"]],
                            r["Longitude"],
                            r["Latitude"],
                            "HDX ETH",
                        )
                    except ValueError:
                        skipped += 1
                        continue
                    row["region"] = r["admin1Pcod"]
                else:
                    row = site(
                        f"{iso}:{edition}:{i}",
                        r["school_name"],
                        "school",
                        r["longitude"],
                        r["latitude"],
                        "Giga",
                    )
                    row["education_level"] = r["education_level"]
                result.append(row)
                if len(result) > 100000:
                    raise ValueError("Inventory exceeds review budget")
        return result, skipped

    data = read("HDX inventory", url, "inventory_csv", parse)
    if not data:
        return []
    report["receipts"]["HDX inventory"].update(meta)
    report["skipped_invalid_locations"] = data[1]
    return data[0]
