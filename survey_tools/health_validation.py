"""Publisher-specific evidence, optional satellite checks and registry matching."""
import csv
from datetime import date
import math
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory

from .geo_store import GeoError, filehash
from .geo_catalog import specialized
from .health_data import retrieve


def run_tool(name, *args):
    executable = shutil.which(name)
    if not executable:
        raise ValueError("Missing " + name)
    try:
        return subprocess.run([executable, *args], check=True, timeout=45,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout.decode("utf8")
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError("Cannot read PDF evidence") from exc


def sectors(text, year):
    """Recognise the two CAPMAS time series, including embedded Symbol digits."""
    pages = text.translate({0xf030+i:str(i) for i in range(10)}).split("\f")
    counts = {}
    for index, page in enumerate(pages, 1):
        flat = " ".join(page.lower().split())
        if "total number of hospitals, beds" not in flat or "beds hospitals" not in flat:
            continue
        for sector in ("government", "private"):
            if "in the "+sector+" sector" not in flat:
                continue
            series = {}
            for line in page.splitlines():
                digits = re.findall(r"\d+", line)
                if len(digits) == 10 and int(digits[0]) == int(digits[-1]):
                    y = int(digits[0])
                    if y in series or not 0 < int(digits[8]) <= int(digits[7]):
                        raise ValueError("Ambiguous hospital column")
                    series[y] = int(digits[8])
            if sector in counts or sorted(series) != list(range(year-9, year+1)):
                raise ValueError("Unexpected CAPMAS series")
            counts[sector] = dict(page=index, hospitals=series[year])
    if len(counts) != 2:
        raise ValueError("Missing sector")
    return dict(year=year, sectors=counts, unit="hospitals",
                value=sum(v["hospitals"] for v in counts.values()))


def egypt(cache, audit, check):
    from copy import deepcopy
    from .capmas_health_2024 import OBSERVATIONS, SOURCE
    _latest_egypt(cache,audit,check)
    cap = audit["national"].get("capmas_hospitals")
    # Use bundled snapshot if no data, or if governorates parsing failed
    if not cap or not cap.get("governorates"):
        archived = deepcopy(OBSERVATIONS)
        archived["origin"] = "bundled_snapshot"
        audit["national"]["capmas_hospitals"] = archived
        audit["receipts"]["CAPMAS hospitals"] = dict(SOURCE)


def _latest_egypt(cache, audit, check):
    ref = audit["references"].get("CAPMAS")
    if not ref or ref["year"] > date.today().year:
        return
    def parse(path):
        text = run_tool("pdftotext","-layout","-f","1","-l","100",str(path),"-")
        totals = sectors(text,ref["year"])
        try:
            totals["governorates"] = governorates(text,totals)
        except (ValueError,KeyError,IndexError):
            totals["governorates"] = None
        return totals
    totals, receipt = retrieve(cache,[(ref["publication"],"capmas_health",parse)],audit["failures"],check)
    if totals:
        audit["national"]["capmas_hospitals"] = totals
        audit["receipts"]["CAPMAS hospitals"] = receipt


def scan(path, check):
    """Trusted local scans. OCR results require review and never enter counts."""
    if path.suffix.lower() != ".pdf" or path.stat().st_size > 32*1024**2:
        raise ValueError("Expected a local PDF up to 32 MiB")
    langs = run_tool("tesseract","--list-langs").splitlines()
    lang = "ara+eng" if "ara" in langs else "eng"
    pages, alternate = [], []
    with TemporaryDirectory() as tmp:
        run_tool("pdftoppm","-f","1","-l","5","-scale-to","2400","-png",str(path.resolve()),str(Path(tmp)/"scan"))
        for image in sorted(Path(tmp).glob("scan-*.png")):
            check()
            text = run_tool("tesseract",str(image),"stdout","-l",lang,"--psm","6")
            check()
            other = run_tool("tesseract",str(image),"stdout","-l",lang,"--psm","4",
                             "-c","preserve_interword_spaces=1")
            digits = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹","01234567890123456789")
            alternate.append([line.translate(digits)[:300] for line in other.splitlines() if re.search(r"\d",line)][:100])
            pages.append([line[:300] for line in text.splitlines() if re.search(r"\d",line)][:100])
    if not any(pages+alternate):
        raise ValueError("No numeric candidates in first five pages")
    return dict(language=lang,review_required=True,first_five_pages=pages,column_pass=alternate,sha256=filehash(path,check))


def coverage(path, country, areas, check):
    """User supplies the official roster and a reviewed crosswalk, one row per facility."""
    breakdown = {k:dict(expected=0,matched=0,pct=None) for k in areas}
    expected, matched, assigned = set(), set(), set()
    with path.open(encoding="utf-8-sig",newline="") as stream:
        for row in csv.DictReader(stream):
            check()
            key = row["area"]
            official, uid = row["official_id"].strip(), row["uid"].strip()
            if (row["iso"] != country or key not in areas or not official or
                    official in expected or (uid and (uid not in areas[key] or uid in assigned))):
                raise ValueError("Wrong scope, unknown hospital or duplicate crosswalk entry")
            entry = breakdown[key]
            entry["expected"] += 1
            entry["matched"] += int(bool(uid))
            entry["pct"] = 100*entry["matched"]/entry["expected"]
            expected.add(official)
            if uid:
                assigned.add(uid)
                matched.add(official)
    if not expected:
        raise ValueError("Empty roster")
    return dict(by_area=breakdown,expected=len(expected),matched=len(matched),missing=len(expected-matched),
                pct=100*len(matched)/len(expected),sha256=filehash(path,check),
                scope="User-supplied hospital roster only. Completeness of roster not established.")


def satellite(cache, points, check, limit=3, *, samples=None):
    """Sample a bounded number of ESA tiles. Class 50 means built up."""
    from osgeo import gdal
    if not 1 <= limit <= 100:
        raise ValueError("Invalid tile budget")
    grouped = {}
    for x,y in points:
        check()
        if -180 <= x < 180 and -60 <= y < 84:
            grouped.setdefault((3*math.floor(x/3),3*math.floor(y/3)),[]).append((x,y))
    valid = built = 0
    receipts, failures = [], []
    for x,y in sorted(grouped,key=lambda k:(-len(grouped[k]),k))[:limit]:
        url,version = specialized("cover",dict(lon=x,lat=y))
        try:
            with cache.fetch(url,"tif",check,version=version) as (path,info):
                ds = gdal.OpenEx(str(path),gdal.OF_RASTER,allowed_drivers=["GTiff"])
                if not ds:
                    raise GeoError("Invalid tile")
                try:
                    if (ds.RasterCount!=1 or ds.RasterXSize!=36000 or ds.RasterYSize!=36000
                            or not ds.GetSpatialRef() or ds.GetSpatialRef().GetAuthorityCode(None)!="4326"
                            or any(abs(a-b)>1e-9 for a,b in zip(ds.GetGeoTransform(),(x,1/12000,0,y+3,0,-1/12000)))):
                        raise GeoError("Unexpected WorldCover grid")
                    tile_samples = {}
                    for lon,lat in grouped[x,y]:
                        check()
                        pixel = ds.ReadRaster(min(35999,int((lon-x)*12000)),35999-min(35999,int((lat-y)*12000)),1,1)
                        if pixel and pixel[0] in (10,20,30,40,50,60,70,80,90,95,100):
                            tile_samples[lon,lat] = pixel[0]
                    if samples is not None:
                        samples.update(tile_samples)
                    for point in grouped[x,y]:
                        if point in tile_samples:
                            valid += 1
                            built += int(tile_samples[point]==50)
                    receipts.append(dict(url=url,sha256=info["sha256"],retrieved=info.get("retrieved")))
                finally:
                    ds = None
        except (GeoError, RuntimeError):
            failures.append(url)
    return dict(valid=valid,built=built,missing=len(points)-valid,receipts=receipts,failed=failures,
                skipped_tiles=max(0,len(grouped)-limit),credit="ESA WorldCover 2021 v200 CC BY 4.0, modified Copernicus Sentinel data",
                scope="Land cover at interior points only, not facility classification")


def provenance(audit):
    """Screen known mirrors. A pass never confers redistribution rights."""
    families = {}
    aliases = {"healthsites":"osm","openstreetmap":"osm","hot":"osm","osmhot":"osm",
               "osmhealthsites":"osm","worldbank":"wpp-bank","unwpp2024":"wpp-bank",
               "wpp":"wpp-bank","unwpp":"wpp-bank","wb":"wpp-bank"}
    def add(name):
        key = "".join(c for c in name.casefold() if c.isalnum())
        families.setdefault(aliases.get(key,key),set()).add(name)
    for name in audit.get("receipts",{}):
        add(name)
    for name in audit.get("national",{}).get("latest",{}):
        add(name)
    checks = []
    for row in audit.get("reference",{}).get("rows",[]):
        add(row["family"])
        license_id = str(row["license"]).strip().upper()
        checks.append(dict(source=row["source"], license=license_id,
                           recognized=license_id in {"CC-BY-4.0","CC0-1.0","ODBL-1.0","OGL-UK-3.0"}))
    return dict(shared_or_related=[sorted(v) for v in families.values() if len(v)>1],
                declared_licenses=checks,independence_verified=False,redistribution="review publisher terms")


CMS = "https://data.cms.gov/provider-data/api/1/metastore/schemas/dataset/items/xubh-q36u"


def cms_release(path):
    import json
    meta = json.loads(path.read_bytes())
    urls = [d["downloadURL"] for d in meta["distribution"] if d["mediaType"]=="text/csv"]
    if (meta["identifier"]!="xubh-q36u" or meta["title"]!="Hospital General Information"
            or len(urls)!=1 or not re.fullmatch(
                r"https://data\.cms\.gov/provider-data/sites/default/files/resources/[a-zA-Z0-9_-]+/"
                r"Hospital_General_Information(?:_\d+)?\.csv",urls[0])):
        raise ValueError("Unexpected CMS catalogue")
    released = date.fromisoformat(meta["released"])
    if released > date.today():
        raise ValueError("Future release")
    return dict(url=urls[0], released=released.isoformat(),license=meta.get("license"))


def cms_counts(path):
    from collections import Counter
    ids, states = set(), Counter()
    with path.open(encoding="utf-8-sig",newline="") as stream:
        for row in csv.DictReader(stream,strict=True):
            uid, state = row["Facility ID"], row["State"]
            if (uid in ids or not re.fullmatch("[A-Z0-9]{6}",uid) or
                    not re.fullmatch("[A-Z]{2}",state) or not row["Hospital Type"]):
                raise ValueError("Invalid CMS record")
            ids.add(uid)
            states[state] += 1
    if not ids:
        raise ValueError("Missing CMS records")
    return dict(records=len(ids),by_state=dict(states),scope="Medicare registered hospital IDs only")


def medicare(cache, audit, check):
    failures = audit["failures"]
    release, meta = retrieve(cache,[(CMS,"json",cms_release)],failures,check)
    if release:
        audit["receipts"]["CMS catalogue"] = meta
        counts, receipt = retrieve(cache,[(release["url"],"cms_hospitals",cms_counts)],failures,check)
        if counts:
            audit["receipts"]["CMS records"] = receipt
            audit["national"]["medicare"] = dict(**release,**counts)


def governorates(text, totals):
    """Match CAPMAS tables 2 and 32 by label rather than row order."""
    labels = ("Cairo|Alexandria|Port Said|Suez|Ismailia|Damietta|Dakahlia|Sharkia|Kalyoubia|"
              "Kafr El Sheikh|Gharbia|Menoufia|Behera|Giza|Beni Suef|Fayoum|Menia|Asyut|"
              "Sohag|Qena|Aswan|Red Sea|El Wadi El Gidid|Matrouh|North Sinai|South Sinai|Luxor").split("|")
    aliases = dict(zip(("Alsharqia","Kaliobeya","Algharbia","Monoufia","Albuhayra","Bani Sweif",
                       "Assuit","Elwady El Geded","South of Sinaa","Luxour","Luxur"),
                      ("Sharkia","Kalyoubia","Gharbia","Menoufia","Behera","Beni Suef","Asyut",
                       "El Wadi El Gidid","South Sinai","Luxor","Luxor")))
    rows = {name:{} for name in labels}
    pages = text.translate({0xf030+k:str(k) for k in range(10)}).split("\f")
    for i,sector in [(30,"government"),(96,"private"),(97,"private")]:
        page = pages[i-1]
        header = " ".join(page.lower().split())
        if str(totals["year"]) not in header or sector+" sector" not in header or "hospital" not in header:
            raise ValueError("Unexpected CAPMAS page")
        for line in page.splitlines():
            parts = re.findall("[A-Za-z]+|[0-9]+",line)
            name = " ".join(s for s in parts if s.isalpha())
            name = aliases.get(name,name)
            if name in rows:
                if sector in rows[name] or not parts[-1].isdigit():
                    raise ValueError("Ambiguous governorate")
                rows[name][sector] = int(parts[-1])
    for sector in ("government","private"):
        if sum(r[sector] for r in rows.values()) != totals["sectors"][sector]["hospitals"]:
            raise ValueError("Governorates disagree with national series")
    return {k:dict(**r,total=sum(r.values())) for k,r in rows.items()}


def match_sites(rows, check):
    """Conservative one-to-one suggestions for government and OSM records."""
    from collections import defaultdict
    import unicodedata

    def normalize(value):
        text = unicodedata.normalize("NFKD",value).casefold()
        text = text.translate(str.maketrans("ى٠١٢٣٤٥٦٧٨٩","ي0123456789"))
        return "".join(c for c in text if c.isalnum() and c!="ـ")

    def keys(r):
        names = [r["name"],*r.get("aliases",[])]
        return {(r["category"],n) for n in map(normalize,names) if n}

    def distance(a,b):
        lat1,lat2 = map(math.radians,(a["lat"],b["lat"]))
        h = math.sin((lat1-lat2)/2)**2+math.cos(lat1)*math.cos(lat2)*math.sin(math.radians(a["lon"]-b["lon"])/2)**2
        return 12742017.6*math.asin(min(1,math.sqrt(h)))

    by_name, officials = defaultdict(list), {}
    for r in rows:
        if r["provider"].startswith("OSM"):
            for key in keys(r):
                by_name[key].append(r)
        else:
            officials[r["uid"]] = r
    conflicts = []
    hits, reverse = {},defaultdict(list)
    for uid,r in officials.items():
        check()
        hits[uid] = []
        candidates = {c["uid"]:c for k in keys(r) for c in by_name.get(k,())}
        for candidate in candidates.values():
            d = distance(r,candidate)
            if d <= 100:
                if any(r.get(k) and candidate.get(k) and normalize(r[k])!=normalize(candidate[k])
                       for k in ("address","postcode")):
                    conflicts.append([uid,candidate["uid"]])
                    continue
                hits[uid].append((candidate["uid"],round(d,2)))
                reverse[candidate["uid"]].append(uid)
    pairs = {uid:v[0] for uid,v in hits.items() if len(v)==1 and len(reverse[v[0][0]])==1}
    return dict(official_records=len(officials),suggested=pairs,address_conflicts=conflicts,
                ambiguous=[k for k,v in hits.items() if v and k not in pairs],
                unmatched=[k for k,v in hits.items() if not v] if by_name else None,
                scope="Same category, normalized names or local aliases within 100 m. Conflicting addresses held back. Review before use. Not national coverage.")
