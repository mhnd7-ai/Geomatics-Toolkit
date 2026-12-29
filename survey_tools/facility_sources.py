"""Restricted catalogues for named health facilities. No inferred locations."""
import csv
import io
import json
import math
import re
import unicodedata
from html.parser import HTMLParser
from urllib.parse import quote
from zipfile import ZipFile

from .geo_store import MB, filehash
from .health_data import ISO, retrieve
from .publisher_routes import CAPMAS

MOHP = "https://www.mohp.gov.eg/QuickServiceDetails.aspx?subject_id=2115"
STATS = CAPMAS + "/api/Publication/Search?keyWord=" + quote("الخدمات الصحية") + "&PageSize=50&CurrentPage=1"
NY = "https://health.data.ny.gov/"
CA = "https://www150.statcan.gc.ca/n1/en/pub/13-26-0001/2020001/ODHF_v1.1.zip"
NHS = "https://www.opendata.nhs.scot/"
HDX = "https://data.humdata.org/api/3/action/"
TYPES = {"laboratory", "ambulance_station", "hospital", "clinic", "pharmacy", "doctors", "dentist", "health_post",
         "ambulatory", "residential", "treatment_center"}


def json_data(path):
    return json.loads(path.read_bytes())


def bulletin(path):
    data = json_data(path)
    if data["page"]["totalPages"] != 1 or len(data["data"]) != data["page"]["totalCount"]:
        raise ValueError("Incomplete health catalogue")
    choices = []
    for row in data["data"]:
        detail = row["publicationDetail"]
        link = detail.get("pdfUrl") or ""
        if (row["id"] == 42 and row["name"].strip()=="إحصاءات الخدمات الصحية"
                and re.fullmatch(r"/(?:Publication|News)/Pdf/[a-fA-F0-9-]{36}\.pdf",link)
                and type(detail["year"]) is int and 1900 <= detail["year"] <= 2100):
            choices.append((detail["year"], CAPMAS+link))
    year, url = max(choices)
    return dict(year=year, publication=url, use="reference only")


class Directory(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows = []
        self.row = []
        self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.row = []
        if tag in ("td","th"):
            self.cell = []

    def handle_data(self, text):
        if self.cell is not None:
            self.cell.append(text)

    def handle_endtag(self, tag):
        if tag in ("td","th") and self.cell is not None:
            self.row.append(" ".join("".join(self.cell).split()))
            self.cell = None
        if tag == "tr" and len(self.row)==5 and "مستشف" in self.row[2] and self.row[3].isdigit():
            self.rows.append(self.row[:3])


def ministry(path):
    parser = Directory()
    parser.feed(path.read_text(encoding="utf-8-sig"))
    if not parser.rows:
        raise ValueError("No identifiable hospital names")
    return dict(directory=parser.rows, use="names only, no coordinates")


def site(uid, name, kind, x, y, provider, method="point"):
    x, y = float(x), float(y)
    if not (-180<=x<=180 and -90<=y<=90) or (x==0 and y==0) or kind not in TYPES:
        raise ValueError("Invalid location or type")
    if not uid or not isinstance(name,str):
        raise ValueError("Missing site identity")
    return dict(uid=uid, name=" ".join(name.split())[:250], category=kind, lon=x, lat=y,
                provider=provider, location=method)


def government(path, iso, check):
    data = []
    if iso == "CAN":
        if filehash(path,check)!="6b93af828f344bab88f1521be2d343d453f1a70adbe0e0911c2c7bca1cab4ebe":
            raise ValueError("Canadian edition changed")
        with ZipFile(path) as z:
            rows = csv.DictReader(io.StringIO(z.read("ODHF_v1.1/odhf_v1.1.csv").decode("cp1252")))
        field, ident = "odhf_facility_type","index"
        classes = {"hospitals":"hospital","ambulatory health care services":"ambulatory",
                   "nursing and residential care facilities":"residential"}
    else:
        rows = json_data(path)
        if len(rows)>=50000:
            raise ValueError("Truncated NY register")
        field, ident = "fac_desc_short","fac_id"
        classes = {"hosp":"hospital","dtc":"treatment_center"}
    for row in rows:
        check()
        category = classes.get(str(row.get(field)).lower())
        if not category or not row.get("longitude") or not row.get("latitude"):
            continue
        entry = site(iso+":"+row[ident],row["facility_name"],category,row["longitude"],
                         row["latitude"],"StatCan ODHF 1.1" if iso=="CAN" else "NYS DOH")
        entry["address"] = (row.get("address1") or row.get("source_format_str_address")
                            or " ".join(filter(None,[row.get("street_no"),row.get("street_name")]))).strip()[:250]
        entry["postcode"] = (row.get("postal_code") or row.get("fac_zip") or "").strip()[:12]
        data.append(entry)
    if not data:
        raise ValueError("No facilities")
    return data


def hot_url(iso):
    return ("https://production-raw-data-api.s3.amazonaws.com/ISO3/"+iso+
            "/health_facilities/hotosm_"+iso.lower()+"_health_facilities_osm_geojson.zip")


def locate(path,iso,second):
    info = json_data(path)["result"]
    if second:
        info = next((d for d in info["results"] if d["organization"]["name"]=="healthsites"),None)
    expected = "healthsites" if second else "hot"
    if not info or info["organization"]["name"]!=expected or iso.lower() not in [g["name"] for g in info["groups"]]:
        raise ValueError("Wrong publisher or country")
    for r in info["resources"]:
        url = r["url"]
        if r["format"]!="GeoJSON":
            continue
        if (not second and url==hot_url(iso)) or (second and re.fullmatch(
                r"https://data\.humdata\.org/dataset/[a-f0-9-]{36}/resource/[a-f0-9-]{36}/download/[a-z0-9_-]+\.geojson",url)):
            return dict(link=url,date=info.get("dataset_date"),license=info.get("license_title"))
    raise ValueError("No reviewed route")


def inactive(tags):
    return (str(tags.get("operational_status","")).lower() in {"closed","abandoned","disused"}
            or any(str(tags.get(k,"")).lower()=="yes" for k in ("disused","abandoned","demolished","closed"))
            or str(tags.get("opening_hours","")).lower()=="closed")


def osm_sites(path, iso, second, check, closed=None):
    from qgis.core import QgsGeometry
    if second:
        obj = json_data(path)
    else:
        with ZipFile(path) as z:
            if z.getinfo("README.txt").file_size>65536 or z.getinfo("health_facilities.geojson").file_size>128*MB:
                raise ValueError("Oversize extract")
            if not re.search(r"Country \(ISO3\):\s*"+iso+r"\b",z.read("README.txt").decode()):
                raise ValueError("Wrong OSM country")
            obj = json.loads(z.read("health_facilities.geojson"))
    if obj["type"]!="FeatureCollection":
        raise ValueError("Invalid collection")
    result = []
    for f in obj["features"]:
        check()
        tags = f["properties"]
        kind = next((tags.get(k) for k in ("amenity","healthcare","emergency") if tags.get(k) in TYPES), None)
        geom = f.get("geometry")
        if not kind or not geom:
            continue
        uid = str(tags["osm_type"])+"/"+str(tags["osm_id"]) if second else tags["id"]
        if not re.fullmatch(r"(node|way|relation)/[0-9]+",uid):
            continue
        if inactive(tags):
            if closed is not None:
                closed.append("osm:"+uid)
            continue
        method = "point"
        if geom["type"]=="Point":
            x,y = geom["coordinates"][:2]
        elif geom["type"] in ("Polygon","MultiPolygon"):
            from osgeo import ogr
            poly = ogr.CreateGeometryFromJson(json.dumps(geom))
            if not poly:
                continue
            g = QgsGeometry()
            g.fromWkb(bytes(poly.ExportToWkb()))
            g = g.pointOnSurface()
            if g.isEmpty():
                continue
            x,y = g.asPoint()
            method = "polygon interior"
        else:
            continue
        entry = site("osm:"+uid,tags.get("name") or tags.get("name_en") or "",kind,x,y,
                     "OSM Healthsites" if second else "OSM HOT",method)
        entry["aliases"] = sorted({v[:250] for k,v in tags.items() if isinstance(v,str) and v and
                                   (k.startswith(("name:","name_")) or k in ("alt_name","official_name"))})[:12]
        entry["address"] = " ".join(str(tags.get(k) or tags.get(k.replace(":","_")) or "")
                                    for k in ("addr:housenumber","addr:street")).strip()[:250]
        entry["postcode"] = str(tags.get("addr:postcode") or tags.get("addr_postcode") or "")[:12]
        result.append(entry)
    if not result:
        raise ValueError("No OSM facilities")
    return result


def nhs_resource(path):
    data = json_data(path)["result"]
    if data["organization"]["name"]=="isd" and data["name"]=="hospital-codes":
        for resource in data["resources"]:
            url = resource["url"]
            if re.fullmatch(r"https://www\.opendata\.nhs\.scot/dataset/[0-9a-f-]{36}/resource/[0-9a-f-]{36}/download/hospitals\.csv",url):
                return url
    raise ValueError("Unknown NHS resource")


def nhs_names(path):
    with path.open(encoding="utf-8-sig") as f:
        names = {r["HospitalCode"]:r["HospitalName"] for r in csv.DictReader(f)}
    if not names:
        raise ValueError("Empty NHS register")
    return dict(scope="Scotland only", names=names, use="directory, no coordinates")


def ny_resource(path):
    d = json_data(path)
    if d["id"]!="vn5v-hh5r" or d["attribution"]!="New York State Department of Health":
        raise ValueError("Unexpected publisher")
    return dict(name=d["name"],scope="New York State only",updated=d["rowsUpdatedAt"])


def surface(path):
    d = json_data(path)["result"]
    if d["organization"]["name"]=="data-for-children-collaborative" and any(g["name"]=="egy" for g in d["groups"]):
        for r in d["resources"]:
            if r["url"]=="https://s3.eidf.ac.uk/eidf158-motorised-travel-time-maps/service_area_Egypt_motorised.tif":
                return dict(url=r["url"], unit="seconds",license=d.get("license_title"),use="optional model, not a facility register")
    raise ValueError("Unrecognized travel dataset")


def discover(cache, iso, supplemental, check):
    if iso not in ISO:
        raise ValueError("Expected ISO alpha-3")
    audit = dict(country=iso,closed_ids=[], receipts={}, failures=[], references={})
    def load(tag,url,kind,parse):
        value, receipt = retrieve(cache,[(url,kind,parse)],audit["failures"],check)
        if receipt:
            audit["receipts"][tag] = receipt
        return value

    refs = audit["references"]
    sites = []
    if iso == "EGY":
        refs["CAPMAS"] = load("CAPMAS",STATS,"json",bulletin)
        refs["MOHP"] = load("MOHP",MOHP,"moh_directory",ministry)
        refs["CPAS"] = load("CPAS",HDX+"package_show?id=egypt-motorised-travel-time-in-seconds-to-nearest-health-centre","json",surface)
    if iso == "GBR":
        url = load("NHS directory",NHS+"api/3/action/package_show?id=hospital-codes","json",nhs_resource)
        if url:
            refs["NHS Scotland"] = load("NHS Scotland",url,"health_csv",nhs_names)
    if iso == "USA":
        refs["NY"] = load("NY catalogue",NY+"api/views/vn5v-hh5r.json","json",ny_resource)
        sites = load("NYS DOH",NY+"resource/vn5v-hh5r.json?$limit=50000","json",
                     lambda path: government(path,iso,check)) or []
    if iso == "CAN":
        sites = load("StatCan ODHF 1.1",CA,"zip",lambda path: government(path,iso,check)) or []
    audit["government_points"] = len(sites)
    if supplemental:
        for second in (False,True):
            tag = "OSM Healthsites" if second else "OSM HOT"
            query = ("package_search?q=healthsites&fq=groups:"+iso.lower() if second else
                     "package_show?id=hotosm_"+iso.lower()+"_health_facilities")
            resource = load(tag+" catalogue",HDX+query,"json",lambda p: locate(p,iso,second))
            if not resource and second:
                continue
            refs[tag] = resource
            url = resource["link"] if resource else hot_url(iso)
            points = load(tag,url,"json" if second else "zip",lambda p: osm_sites(p,iso,second,check,audit["closed_ids"]))
            if points:
                sites.extend(points)
                audit["osm_route"] = tag
                if second:
                    from .resilience import record
                    record("health_sites","recovered_osm_alternative")
                break
    return sites,audit


def deduplicate(sites, check):
    """Keep provider order. Only join same-type named cross-source records within 20 m."""
    from itertools import product
    kept, merged, seen, grid = [], [], {}, {}
    for s in sites:
        check()
        name = " ".join(unicodedata.normalize("NFKC",s["name"]).casefold().split())
        lon, lat = math.radians(s["lon"]),math.radians(s["lat"])
        xyz = (math.cos(lat)*math.cos(lon), math.cos(lat)*math.sin(lon), math.sin(lat))
        cell = tuple(math.floor(x*6371008.8/20) for x in xyz)
        other = seen.get(s["uid"])
        reason = "source id"
        if other and (other["category"]!=s["category"] or (other["lon"],other["lat"])!=(s["lon"],s["lat"])):
            raise ValueError("Conflicting facility identifier")
        if not other and name:
            reason = "same normalized name and type within 20 m"
            for key in product(*(range(v-1,v+2) for v in cell)):
                for v,old in grid.get((name,s["category"],key),()):
                    conflict = any(old.get(k) and s.get(k) and old[k].casefold()!=s[k].casefold()
                                   for k in ("address","postcode"))
                    if not conflict and old["provider"]!=s["provider"] and math.dist(v,xyz)*6371008.8<=20:
                        other = old
                        break
                if other:
                    break
        seen[s["uid"]] = s
        if other:
            merged.append(dict(kept=other["uid"], removed=s,reason=reason))
        else:
            kept.append(s)
            if name:
                grid.setdefault((name,s["category"],cell),[]).append((xyz,s))
    return kept,merged
