"""Bounded HTTPS transport, immutable cache generations and safe ZIP staging."""

from .resilience import replace, record as recovery_event
import secrets
from .geo_resume import Partial, atomic, cleanup, space, proxy_handlers
import hashlib
import http.client
import json
import math
import os
import re
import shutil
import ssl
import stat
import time
import threading
import zipfile
from contextlib import contextmanager
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit
from urllib.request import Request, HTTPRedirectHandler, HTTPSHandler, build_opener
from urllib.error import HTTPError, URLError


HOSTS = set(
    "services.ga.gov.au gateway.euro.who.int nhm.tn.gov.in data.cms.gov ec.europa.eu population.un.org api.uis.unesco.org sdmx.oecd.org www.mohp.gov.eg health.data.ny.gov www150.statcan.gc.ca www.opendata.nhs.scot production-raw-data-api.s3.amazonaws.com ghoapi.azureedge.net api.worldbank.org storage.data.gov.my api.data.gov.my storage.dosm.gov.my www.scotlandscensus.gov.uk www.nisra.gov.uk services-eu1.arcgis.com unstats.un.org www.capmas.gov.eg:8080 api.census.gov services1.arcgis.com services5.arcgis.com ws.cso.ie servicodados.ibge.gov.br sis.gov.eg www.sis.gov.eg www.nomisweb.co.uk geoftp.ibge.gov.br www2.census.gov www.inegi.org.mx apisidra.ibge.gov.br gis.earthdata.nasa.gov data.source.coop data.humdata.org www.geoboundaries.org geoboundaries.org naturalearth.s3.amazonaws.com download.geofabrik.de overpass-api.de hub.worldpop.org data.worldpop.org esa-worldcover.s3.eu-central-1.amazonaws.com copernicus-dem-30m.s3.amazonaws.com data.hydrosheds.org".split()
)
PUBLICATIONS = frozenset(
    "www.deps.gov.bn nsb.gov.bt www.education.gov.za new.cisstat.org www.geostat.ge stat.uz www.armstat.am stat.gov.kz www.moh.gov.om "
    "hdc.gov.mn www.ecuadorencifras.gob.ec dosweb.dos.gov.jo www.nhc.gov.cn www.kemkes.go.id "
    "fcsc.gov.ae www.stats.gov.sa www.dosm.gov.my www.pbs.gov.pk".split()
)
HOSTS.update(PUBLICATIONS, {"data.gov.sg", "openstat.psa.gov.ph", "www.data.gov.qa","www.data.gov.bh","sdmx.data.unicef.org", "opendata.paho.org", "www.moh.gov.sg"})
AGENT = "Geomatics-Toolkit/1.10.1 (+https://github.com/mhnd7-ai/Geomatics-Toolkit)"
MB = 1024**2


class GeoError(ValueError):
    """Diagnostics must not contain raw URLs, query text or local paths."""


def managed():
    """Only a deployment administrator may grant access to a private service."""
    url = os.environ.get("GEOMATICS_OVERPASS", "")
    if (
        re.fullmatch(r"https://[a-z0-9.-]+/[a-zA-Z0-9/_-]+", url)
        and urlsplit(url).hostname not in HOSTS
    ):
        return url
    return None


MY_CATALOGUE = "https://data.gov.my/data-catalogue/hospital_beds"

def safe_url(url):
    if url == MY_CATALOGUE:
        return "data.gov.my"
    from .hospital_sources import URLS as hospital_urls
    from .hospital_evidence import DIGEST, ZURL
    from .hospital_national import URLS as national_urls
    if url in national_urls.values():
        return urlsplit(url).hostname
    if url in hospital_urls or url in DIGEST or url == ZURL:
        return urlsplit(url).hostname
    if url.startswith(("https://www.ugc.gov.bd/","https://www.moh.gov.rw/","https://www.pcbs.gov.ps/")):
        from .infrastructure_data import UGC,PCBS,RWA
        if url in (*UGC.values(),PCBS,RWA):
            return urlsplit(url).hostname
    if url.startswith(("https://davidmegginson.github.io/","https://mohesr.gov.eg/","https://internationalschools.edb.gov.hk/")):
        from .civic_services import AIR, EGY, HK
        if url in (AIR, EGY, HK):
            return urlsplit(url).hostname
    if url.startswith("https://laichau.gov.vn/"):
        from .hospital_updates import VIETNAM
        if url == VIETNAM:
            return urlsplit(url).hostname
    if url.startswith(("https://nces.ed.gov/","https://veriportali.tuik.gov.tr/","https://kvmgm.ktb.gov.tr/")):
        from .service_publications import NCES,TURL,ARCH
        if url in (NCES,TURL,ARCH):
            return urlsplit(url).hostname
    if url.startswith(("https://query.wikidata.org/","https://data.unesco.org/","https://data.education.gouv.fr/","https://www.ugc.gov.in/","https://www.pib.gov.in/")):
        from .service_feeds import feeds
        if any(url==link for _,_,routes in feeds() for link,_,_ in routes):
            return urlsplit(url).hostname
    if re.fullmatch(r"https://earth-search\.aws\.element84\.com/v1/collections/sentinel-2-l2a/items\?bbox=-?[0-9.]+,-?[0-9.]+,-?[0-9.]+,-?[0-9.]+\&limit=30", url) or re.fullmatch(r"https://sentinel-cogs\.s3\.us-west-2\.amazonaws\.com/sentinel-s2-l2a-cogs/[0-9]{1,2}/[A-Z]/[A-Z]{2}/20[0-9]{2}/[0-9]{1,2}/S2[ABC]_[0-9]{2}[A-Z]{3}_[0-9]{8}_[0-9]+_L2A/(TCI|SCL)\.tif",url):
        return urlsplit(url).hostname
    p = urlsplit(url)
    if (
        p.scheme != "https"
        or (p.netloc not in HOSTS and url.partition("?")[0] != managed())
        or p.fragment
        or any(c in url for c in "\\\r\n\t ")
    ):
        raise GeoError("Untrusted provider URL")
    return p.hostname


class CacheMiss(GeoError):
    """No validated entry exists for this offline request."""


class PermanentError(GeoError):
    """Do not retry this request without a URL, trust or permission change."""

    def __init__(self, reason, http=None):
        super().__init__(reason)
        self.http = http


class NetworkError(GeoError):
    def __init__(self, message):
        super().__init__(message)
        self.diagnostic = {
            "reason": message,
            "http": int(message[-3:]) if message.startswith("Provider HTTP ") else None,
        }


class Throttled(NetworkError):
    def __init__(self, reason, seconds):
        super().__init__(reason)
        self.seconds = seconds


class Redirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urlsplit(newurl)
        hdx = (
            safe_url(req.full_url) == "data.humdata.org"
            and target.scheme == "https"
            and target.netloc == "s3.us-east-1.amazonaws.com"
            and target.path
            == "/hdx-production-filestore/resources/ed434b8a-450b-4bbe-b604-c731ca82a0d7/egy_admin_boundaries.geojson.zip"
        )
        resource = re.fullmatch(r"/dataset/[a-f0-9-]{36}/resource/([a-f0-9-]{36})/download/([a-z0-9_-]+\.geojson)",
                                urlsplit(req.full_url).path)
        if (resource and safe_url(req.full_url) == "data.humdata.org" and
                newurl.split("?", 1)[0] == "https://s3.us-east-1.amazonaws.com/hdx-production-filestore/resources/"
                + resource[1] + "/" + resource[2]):
            hdx = True
        if target.path.endswith(".csv") and safe_url(req.full_url) == "data.humdata.org":
            from .facility_counts import FILES
            if req.full_url in FILES.values():
                resource_id, _, filename = req.full_url.rsplit("/", 3)[1:]
                hdx = (target.scheme == "https" and target.netloc == "s3.us-east-1.amazonaws.com"
                       and target.path == f"/hdx-production-filestore/resources/{resource_id}/{filename}")
        if target.path.endswith("/nigeriahealthfacilities.csv"):
            from .coverage_series import NIGERIA
            hdx = (req.full_url == NIGERIA and target.scheme == "https"
                   and target.netloc == "s3.us-east-1.amazonaws.com"
                   and target.path == "/hdx-production-filestore/resources/4658aa59-0554-4fac-8473-377da4b7a0e9/nigeriahealthfacilities.csv")
        if not hdx and safe_url(req.full_url) != safe_url(newurl):
            raise GeoError("Cross-provider redirect")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class Transport(HTTPSHandler):
    def __init__(self, read):
        super().__init__(context=ssl.create_default_context())
        self.read = read

    def https_open(self, req):
        timeout = self.read

        class Connection(http.client.HTTPSConnection):
            def connect(self):
                super().connect()
                self.sock.settimeout(timeout)

        return self.do_open(Connection, req, context=self._context)


def filehash(path, check):
    h = hashlib.sha256()
    with path.open("rb") as f:
        while b := f.read(MB):
            check()
            h.update(b)
    return h.hexdigest()


def wait(seconds, check):
    until = time.monotonic() + seconds
    while (left := until - time.monotonic()) > 0:
        check()
        time.sleep(min(0.1, left))


def delay(value):
    if not value:
        return 0
    try:
        return max(0, int(value))
    except ValueError:
        try:
            return max(0, parsedate_to_datetime(value).timestamp() - time.time())
        except (ValueError, TypeError, OverflowError):
            return 0


def transfer(
    url, path, check, progress, *, limit, connect=12, read=40, retries=2, opener=None, validators=None, psa_table=False
):
    host = safe_url(url)
    opener = opener or build_opener(Redirect(), Transport(read), *proxy_handlers(host))
    partial = Partial(path)
    endpoint, _, form = url.partition("?")
    public_query = endpoint == "https://overpass-api.de/api/interpreter" and form.startswith("data=")
    recovery = None
    for attempt in range(retries + 1):
        check()
        state = partial.restore(url, limit, check)
        offset = state.get("count", 0)
        etag = state.get("etag")
        headers = {"User-Agent": AGENT, "Accept-Encoding": "identity"}
        if offset:
            headers.update({"Range": f"bytes={offset}-", "If-Range": etag})
        elif validators:
            for field, header in (("etag", "If-None-Match"), ("modified", "If-Modified-Since")):
                value = validators.get(field)
                if isinstance(value, str) and value.isascii() and value.isprintable() and len(value) <= 1024:
                    headers[header] = value
        pause = 2**attempt + secrets.randbelow(500) / 1000
        try:
            request = (
                Request(endpoint, data=form.encode("ascii"), headers=headers)
                if recovery else Request(url, headers=headers)
            )
            if psa_table:
                from .psa_facilities import BEDS, HOSPITALS, SCHOOLS
                if url not in (BEDS, HOSPITALS, SCHOOLS):
                    raise GeoError("Unapproved PSA table")
                request = Request(url, data=b'{"query":[],"response":{"format":"json"}}',
                                  headers={**headers, "Content-Type": "application/json"})
            with opener.open(request, timeout=connect) as response:
                h = response.headers
                if response.status == 206:
                    match = re.fullmatch(
                        r"bytes (\d+)-(\d+)/(\d+)", h.get("Content-Range", "")
                    )
                    if (
                        not offset
                        or not match
                        or int(match[1]) != offset
                        or int(match[2]) + 1 != int(match[3])
                        or h.get("ETag") != etag
                        or state.get("total") != int(match[3])
                        or state.get("modified") != h.get("Last-Modified")
                        or int(h.get("Content-Length", int(match[3]) - offset))
                        != int(match[3]) - offset
                    ):
                        partial.clear()
                        raise ConnectionError("Invalid resumed response")
                    total = int(match[3])
                elif response.status == 200:
                    partial.clear()
                    partial.digest = hashlib.sha256()
                    offset = 0
                    total = int(h.get("Content-Length", "0"))
                else:
                    raise GeoError("Unexpected HTTP response")
                if total < 0 or total > limit:
                    raise GeoError("Download limit exceeded")
                mime = h.get("Content-Type", "").split(";")[0].strip().lower()
                from .publisher_routes import PAGES
                hot_report = re.fullmatch(r"https://production-raw-data-api\.s3\.amazonaws\.com/ISO3/[A-Z]{3}/(health|education)_facilities/hotosm_[a-z]{3}_\1_facilities_report\.html",url)
                from .coverage_expansion import EURO, INDIA
                calendar = mime=="text/html" and (host in {"dadosabertos.ans.gov.br","www.ugc.gov.bd","mohesr.gov.eg","internationalschools.edb.gov.hk","laichau.gov.vn","www.ugc.gov.in","www.pib.gov.in"} or url in {"https://unstats.un.org/home/nso_sites/","https://www.moh.gov.sg/others/resources-and-statistics/health-facilities/","https://opendata.paho.org/en/core-indicators/download-dataset"} or url==MY_CATALOGUE or url==EURO or hot_report or url in PAGES or url=="https://www.mohp.gov.eg/QuickServiceDetails.aspx?subject_id=2115" or url=="https://unstats.un.org/unsd/demographic-social/census/censusdates/")
                from .hospital_evidence import DIGEST
                pdf = mime=="application/pdf" and (url in DIGEST or url==INDIA or host in PUBLICATIONS or host in {"www.capmas.gov.eg","sis.gov.eg","www.sis.gov.eg"})
                if not calendar and not pdf and mime not in {
                    "application/json",
                    "application/xml",
                    "text/xml",
                    "application/osm3s+xml",
                    "application/osm+xml",
                    "application/geo+json",
                    "application/sparql-results+json",
                    "application/octet-stream",
                    "application/gzip", "application/x-gzip", "application/vnd.sdmx.data+csv",
                    "application/zip",
                    "application/x-zip-compressed",
                    "binary/octet-stream",
                    "image/tiff",
                    "application/x-protobuf",
                    "text/plain",
                    "text/csv",
                    "application/vnd.ms-excel",
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    "application/vnd.geo+json",
                    "application/x-pbf",
                    "application/vnd.openstreetmap.data+pbf",
                }:
                    raise GeoError("Unexpected content type")
                etag = h.get("ETag", "")
                if not etag.startswith('"'):
                    etag = None
                space(path, total - offset)
                count = offset
                with path.open("ab" if offset else "wb") as stream:
                    last = offset
                    try:
                        while True:
                            check()
                            # read1 returns per packet, so a slow stream still sees check().
                            data = response.read1(128 * 1024)
                            if not data:
                                break
                            count += len(data)
                            if count > limit:
                                raise GeoError("Download limit exceeded")
                            stream.write(data)
                            partial.digest.update(data)
                            if count - last >= 4 * MB or count == len(data):
                                partial.write(
                                    stream, count, total, etag, h.get("Last-Modified")
                                )
                                last = count
                            progress(count, total)
                    finally:
                        partial.write(
                            stream, count, total, etag, h.get("Last-Modified")
                        )
                    stream.flush()
                    os.fsync(stream.fileno())
                if not count or total and count != total:
                    raise ConnectionError("Incomplete transfer")
                partial.record.unlink(missing_ok=True)
                return dict(
                    **({"recovery": recovery, "method": "POST"} if recovery else {}),
                    resumed_from=offset,
                    attempts=attempt + 1,
                    bytes=count,
                    modified=h.get("Last-Modified"),
                    etag=etag,
                    content_type=mime,
                )
        except HTTPError as exc:
            exc.close()
            if exc.code == 304 and not offset and ("If-None-Match" in headers or "If-Modified-Since" in headers):
                return {"unchanged": True}
            # A gateway may reject the encoded query string. Retry the same
            # read-only query once as form data, preserving cache identity.
            if (public_query and exc.code == 502 and not attempt and retries
                    and not offset and "Retry-After" not in exc.headers):
                wait(max(5, pause), check)
                recovery = "HTTP 502"
                continue
            if exc.code == 416 and offset and attempt < retries:
                partial.clear()
                continue
            if exc.code not in (408, 429, 500, 502, 503, 504):
                raise PermanentError(f"Provider HTTP {exc.code}", exc.code) from None
            pause = max(pause, delay(exc.headers.get("Retry-After")))
            reason = f"Provider HTTP {exc.code}"
            if exc.code == 429:
                raise Throttled(reason, max(pause, 60)) from None
            if exc.headers.get("Retry-After") and (
                pause > 60
                or attempt >= retries
                or host == "overpass-api.de"
                or host not in HOSTS
            ):
                raise Throttled(reason, pause) from None
        except (URLError, ConnectionError, TimeoutError, http.client.HTTPException) as exc:
            if isinstance(getattr(exc, "reason", exc), ssl.SSLCertVerificationError):
                raise PermanentError("Certificate verification failed") from None
            if (public_query and not attempt and retries and not offset
                    and isinstance(getattr(exc, "reason", exc), TimeoutError)
                    and not path.exists()):
                wait(max(5, pause), check)
                recovery = "timeout"
                continue
            reason = "Network unavailable or transfer interrupted"
        if (
            attempt >= retries
            or pause > 60
            or host == "overpass-api.de"
            or host not in HOSTS
        ):
            raise NetworkError(reason)
        wait(pause, check)


def validate_file(path, kind):
    with path.open("rb") as f:
        head = f.read(256)
    if kind == "zip":
        if not zipfile.is_zipfile(path):
            raise GeoError("Invalid archive")
    elif kind in ("moh_directory","who_euro","un_offices","official_page"):
        if b"<" not in head:
            raise GeoError("Missing directory")
    elif kind == "hot_summary":
        if b"<html" not in head.lower():
            raise GeoError("Not a HOT summary")
    elif kind == "cms_hospitals":
        if not head.startswith(b'"Facility ID","Facility Name",'):
            raise GeoError("Unexpected CMS CSV")
    elif kind in ("capmas_health","india_pdf","health_pdf"):
        if not head.startswith(b"%PDF-"):
            raise GeoError("Expected health PDF")
    elif kind == "wpp":
        if not head.startswith(b"\x1f\x8b"):
            raise GeoError("Expected compressed population table")
    elif kind == "hospitals":
        if not head.startswith(b"DATAFLOW,REF_AREA,MEASURE,UNIT_MEASURE,"):
            raise GeoError("Unexpected hospital columns")
    elif kind == "unicef":
        if not head.startswith(b"REF_AREA,INDICATOR,SEX,AGE,"):
            raise GeoError("Unexpected UNICEF CSV")
    elif kind == "nga_facilities":
        if not head.startswith(b"id,name,global_id,"):
            raise GeoError("Unexpected facility CSV")
    elif kind == "airports_csv":
        if not head.decode("utf-8-sig", errors="ignore").startswith('"id","ident","type","name",'):
            raise GeoError("Unexpected airport directory")
    elif kind == "inventory_csv":
        if not head.decode("utf-8-sig", errors="replace").startswith(("school_name,", "Id,Name,Latitude,Longitude,")):
            raise GeoError("Unexpected inventory header")
    elif kind == "schools_csv":
        if not head.startswith(b"state,district,stage,type,date,schools"):
            raise GeoError("Unexpected school dataset columns")
    elif kind == "my_beds_catalogue":
        if path.stat().st_size > 2 * MB or b"<html" not in head.lower():
            raise GeoError("Unexpected catalogue")
    elif kind == "my_beds_parquet":
        if not head.startswith(b"PAR1"):
            raise GeoError("Unexpected MOH format")
    elif kind == "health_csv":
        if not head.startswith((b"HospitalCode,HospitalName,", b"date,state,district,type,beds", b"state,date,sex,age,ethnicity,population")):
            raise GeoError("Unexpected health dataset columns")
    elif kind in ("json", "psa_table"):
        with path.open(encoding="utf-8-sig") as stream:
            obj = json.load(stream)
            if (
                not isinstance(obj, (list, dict))
                or not obj
                or isinstance(obj, dict)
                and ("error" in obj or "remark" in obj)
            ):
                raise GeoError("Incomplete provider response")
    elif kind == "osm":
        if b"<osm" not in head or b"<!DOCTYPE" in head:
            raise GeoError("Invalid OSM response")
        with path.open("rb") as stream:
            tail = b""
            for block in iter(lambda: stream.read(MB), b""):
                if any(
                    token in tail + block
                    for token in [b"<remark", b"<!DOCTYPE", b"<!ENTITY"]
                ):
                    raise GeoError("Incomplete OSM response")
                tail = block[-40:]
            if not tail.strip().endswith(b"</osm>"):
                raise GeoError("Interrupted XML")
    elif kind == "geojson":
        if not head.lstrip().startswith(b"{"):
            raise GeoError("Invalid GeoJSON")
    elif kind == "tif":
        if head[:4] not in (b"II*\0", b"MM\0*", b"II+\0", b"MM\0+"):
            raise GeoError("Invalid TIFF")
    elif kind.startswith("hospital_table_"):
        if not head or path.stat().st_size > 8 * MB or b"<html" in head.lower():
            raise GeoError("Invalid hospital table")
    elif kind != "pbf" or b"OSMHeader" not in head:
        raise GeoError("Invalid dataset")


def default_root():
    from qgis.PyQt.QtCore import QStandardPaths

    return (
        Path(QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation))
        / "survey-tools"
        / "atlas-v1"
    )


class Cache:
    def __init__(
        self,
        root=None,
        *,
        days=30,
        max_stale_days=0,
        max_mb=1024,
        download_mb=256,
        offline=False,
        refresh=False,
        connect=12,
        read=40,
        retries=2,
    ):
        if (
            not all(
                type(x) is int and 1 <= x <= cap
                for x, cap in [
                    (days, 3650),
                    (max_mb, 65536),
                    (download_mb, 4096),
                    (connect, 120),
                    (read, 300),
                ]
            )
            or type(max_stale_days) is not int
            or not 0 <= max_stale_days <= 3650
            or type(retries) is not int
            or not 0 <= retries <= 4
            or type(offline) is not bool
            or type(refresh) is not bool
            or offline
            and refresh
        ):
            raise GeoError("Invalid cache or timeout settings")
        self.root = Path(root or default_root())
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.ttl = days * 86400
        self.max_age = self.ttl + max_stale_days * 86400
        self.limit = max_mb * MB
        self.request = dict(
            limit=min(self.limit, download_mb * MB),
            connect=connect,
            read=read,
            retries=retries,
        )
        self.offline, self.refresh = offline, refresh

    @contextmanager
    def read_series(self, url, kind, check, *, validate):
        """Pin one already committed immutable file without holding the writer lock.

        No metadata or pin is trusted across generations. A racing replacement
        either matches the inspected digest or falls back to serialized fetch.
        The snapshot lives outside the writer's staging/eviction namespace.
        """
        safe_url(url)
        key = hashlib.sha256((kind + " " + url).encode()).hexdigest()
        # A custom fetch can restrict routes even for warm cache hits.
        # Preserve that public policy hook before any direct disk access.
        if getattr(self.fetch, "__func__", None) is Cache.fetch and (self.offline or not self.refresh):
            blob = self.root / (key + ".blob")
            if blob.exists() and not blob.is_symlink():
                with TemporaryDirectory(prefix="read-", dir=self.root.parent) as folder:
                    snap = Path(folder) / blob.name
                    try:
                        os.link(blob, snap)
                    except OSError:
                        # FAT / remote profiles may not support hard links.
                        try:
                            if blob.stat().st_size <= self.request["limit"]:
                                shutil.copyfile(blob, snap)
                        except OSError:
                            snap.unlink(missing_ok=True)
                    if snap.is_file() and not snap.is_symlink():
                        item = self.inspect(key, check, snapshot=snap)
                        if (not item.get("corrupt") and not item["expired"]
                                and item["bytes"] <= self.request["limit"]
                                and (self.offline or not item["stale"] or item.get("collection"))):
                            validate(snap)
                            yield snap, dict(item, cache="hit")
                            return
        with self.fetch(url, kind, check, validate=validate) as result:
            yield result

    @contextmanager
    def locked(self, check):
        from .recovery import acquire

        for i in range(100):
            check()
            try:
                guard = acquire(self.root)
            except ValueError:
                if threading.current_thread() is threading.main_thread():
                    raise GeoError("Cache busy / ذاكرة التخزين مشغولة") from None
                wait(0.1, check)
            else:
                break
        else:
            raise GeoError("Cache busy")
        with guard:
            self.reconcile(check)
            cleanup(self.root)
            for p in self.root.glob("stage-*"):
                if p.is_dir() and not p.is_symlink():
                    shutil.rmtree(p)
            for p in self.root.glob("*.blob"):
                if (
                    re.fullmatch(r"[a-f0-9]{64}", p.stem)
                    and not p.with_suffix(".json").exists()
                ):
                    p.unlink()
            yield

    def reconcile(self, check):
        # The payload rename commits the generation. Finish the metadata
        # rename only if both size and digest agree with that generation.
        for pending in self.root.glob("*.pending"):
            check()
            if not re.fullmatch("[a-f0-9]{64}",pending.stem) or pending.is_symlink():
                continue
            blob = pending.with_suffix(".blob")
            try:
                if pending.stat().st_size>65536 or blob.is_symlink() or not blob.is_file():
                    raise ValueError
                data = json.loads(pending.read_bytes())
                if (not isinstance(data,dict) or not isinstance(data.get("sha256"),str)
                        or data["key"]!=pending.stem or data["bytes"]!=blob.stat().st_size
                        or not 0<data["created"]<=time.time()):
                    raise ValueError
            except (TypeError,ValueError,KeyError):
                pending.unlink()
                recovery_event("atlas_cache","discarded_incomplete_update")
                continue
            if filehash(blob,check)==data["sha256"]:
                replace(pending,pending.with_suffix(".json"),check)
                recovery_event("atlas_cache","recovered_metadata")
            else:
                pending.unlink()
                recovery_event("atlas_cache","discarded_incomplete_update")

    def circuit_count(self, circuit):
        if circuit.is_symlink():
            raise GeoError("Unsafe circuit record")
        if not circuit.exists():
            return 0
        try:
            if circuit.stat().st_size>4096:
                raise ValueError
            state = json.loads(circuit.read_bytes())
            age = time.time()-state["time"]
            if not 0<=age<math.inf or type(state["count"])!=int or state["count"]<0:
                raise ValueError
            count = state["count"]
            if age >= 120:
                return 0
            # Under the cache lock only one caller may probe after cooldown.
            if count >= 3 and age >= min(120, 15 * 2 ** min(3, count - 3)):
                return -count
            return count
        except (ValueError,KeyError,TypeError,OverflowError):
            circuit.unlink()
            recovery_event("atlas_cache","recovered_circuit")
            return 0

    def inspect(self, key, check, *, snapshot=None):
        if not re.fullmatch("[a-f0-9]{64}", key):
            raise GeoError("Invalid cache key")
        meta = self.root / (key + ".json")
        path = snapshot or meta.with_suffix(".blob")
        try:
            if meta.is_symlink() or path.is_symlink() or meta.stat().st_size > 65536:
                raise ValueError
            data = json.loads(meta.read_text(encoding="utf8"))
            if (
                not isinstance(data, dict)
                or data.get("key") != key
                or data["bytes"] != path.stat().st_size
                or filehash(path, check) != data["sha256"]
            ):
                raise ValueError
            age = time.time() - data["created"]
            if not 0 <= age < math.inf:
                raise ValueError
            pin = meta.with_suffix(".pin")
            if pin.is_file() and not pin.is_symlink() and pin.stat().st_size <= 8192:
                names = pin.read_text(encoding="utf8").splitlines()
                data["collections"] = names
                data["collection"] = ", ".join(names)
            return dict(data, stale=age > self.ttl, expired=age > self.max_age, age_days=age / 86400)
        except (OSError, KeyError, TypeError, ValueError, OverflowError):
            return dict(key=key, corrupt=True)

    def keys(self):
        return [
            p.stem
            for p in self.root.glob("*.json")
            if re.fullmatch("[a-f0-9]{64}", p.stem)
        ]

    def pin(self, key, collection, check):
        self.pin_many(key, [collection] if collection else [], check)

    def pin_many(self, key, names, check):
        if not re.fullmatch("[a-f0-9]{64}", key):
            raise GeoError("Invalid cache key")
        if len(names) > 20 or any(not n.strip() or len(n) > 80 or not n.isprintable()
                                  or "://" in n for n in names):
            raise GeoError("Invalid collection name")
        names = list(dict.fromkeys(names))
        with self.locked(check):
            if names and self.inspect(key, check).get("corrupt"):
                raise GeoError("Invalid dataset")
            target = self.root / (key + ".pin")
            if names:
                with TemporaryDirectory(dir=self.root, prefix="stage-") as tmp:
                    record = Path(tmp) / "pin"
                    record.write_bytes("\n".join(names).encode())
                    replace(record, target)
            else:
                target.unlink(missing_ok=True)

    def export_group(self, name, destination, check):
        from .pages import collection

        count = 0
        with self.locked(check), collection(destination, check) as stage:
            for key in self.keys():
                check()
                pin = self.root / (key + ".pin")
                if not pin.is_file():
                    continue
                if pin.is_symlink() or pin.stat().st_size > 8192:
                    raise GeoError("Invalid pin")
                if name not in pin.read_text(encoding="utf8").splitlines():
                    continue
                item = self.inspect(key, check)
                if item.get("corrupt"):
                    raise GeoError("Corrupt dataset")
                blob = stage / (key + ".blob")
                with (self.root / blob.name).open("rb") as src, blob.open("xb") as dst:
                    while chunk := src.read(MB):
                        check()
                        dst.write(chunk)
                if filehash(blob, check) != item["sha256"]:
                    raise GeoError("Copy verification failed")
                shutil.copyfile(self.root / (key + ".json"), blob.with_suffix(".json"))
                blob.with_suffix(".pin").write_text(name, encoding="utf8")
                count += 1
            if not count:
                raise GeoError("Empty collection")
        return count

    def remove(self, key):
        if not re.fullmatch("[a-f0-9]{64}", key):
            raise GeoError("Invalid cache key")
        if (self.root / (key + ".pin")).exists():
            raise GeoError("Unpin first / ألغ التثبيت أولا")
        for folder in self.root.glob("derived-*"):
            if folder.is_symlink() or not folder.is_dir():
                continue
            try:
                source = json.loads((folder / "index.json").read_bytes())["source"]
            except (OSError, KeyError, ValueError, TypeError):
                continue
            if key == source:
                shutil.rmtree(folder)
        for ext in (".json", ".blob", ".part", ".resume"):
            (self.root / (key + ext)).unlink(missing_ok=True)

    def manage(self, check, clear=None):
        with self.locked(check):
            if clear is not None:
                if clear not in self.keys():
                    raise GeoError("Unknown cache key")
                self.remove(clear)
            return [self.inspect(k, check) for k in self.keys()]

    @contextmanager
    def fetch(self, url, kind, check, progress=lambda n, total: None, *, version=None, validate=None, indexed_digest=None):
        host = safe_url(url)
        key = hashlib.sha256((kind + " " + url).encode()).hexdigest()
        with self.locked(check):
            path = self.root / (key + ".blob")
            item = self.inspect(key, check)
            if (not item.get("corrupt") and version is not None
                    and item.get("version") != version
                    and not (self.offline and item.get("version") is None
                             and item["sha256"] == indexed_digest)):
                if self.offline or item.get("collection"):
                    raise CacheMiss("Cache version mismatch")
                item = dict(item,stale=True)
            if not item.get("corrupt") and (
                self.offline
                or item.get("collection")
                or not (item["stale"] or self.refresh)
            ):
                if item["expired"]:
                    raise CacheMiss("Expired cache exceeds permitted age / انتهت صلاحية البيانات")
                if item["bytes"] > self.request["limit"]:
                    raise GeoError("Cached dataset exceeds size limit")
                if validate:
                    validate(path)
                yield path, dict(item, cache="hit")
                return
            if self.offline:
                raise CacheMiss("Offline cache miss or corruption")
            if item.get("corrupt") and path.with_suffix(".pin").exists():
                raise GeoError("Corrupt pinned collection. Restore the original before reuse.")
            circuit = self.root / (host + ".circuit")
            failures = self.circuit_count(circuit)
            stamp = self.root / (host + ".rate")
            if stamp.is_symlink():
                raise GeoError("Unsafe rate record")
            p = self.root / (key + ".part")
            try:
                if failures>=3:
                    raise NetworkError("Provider circuit open")
                if stamp.exists() and stamp.stat().st_mtime>time.time():
                    raise NetworkError("Provider cooldown. Retry later")
                if stamp.exists():
                    interval = 5 if host=="overpass-api.de" or host not in HOSTS else 0.5
                    wait(max(0,min(interval,stamp.stat().st_mtime+interval-time.time())),check)
                stamp.touch()
                try:
                    options = self.request
                    if (not item.get("corrupt") and item["bytes"]<=self.request["limit"]
                            and item.get("version") == version
                            and (item.get("etag") or item.get("modified"))):
                        options = dict(options, validators=item)
                    if kind == "psa_table":
                        options = dict(options, psa_table=True)
                    info = transfer(url,p,check,progress,**options)
                except Throttled as exc:
                    until = time.time()+min(exc.seconds,315360000)
                    os.utime(stamp,(until,until))
                    raise
                except NetworkError:
                    atomic(circuit,dict(time=time.time(),count=abs(failures)+1))
                    raise
                if info.get("unchanged"):
                    if "validators" not in options:
                        raise GeoError("Unexpected not modified response")
                    validate_file(path, kind)
                    if validate:
                        validate(path)
                    check()
                    renewed = {k:v for k,v in item.items() if k not in
                               ("collection", "collections", "expired", "age_days", "stale")}
                    renewed.update(created=time.time(), checked=datetime.now(timezone.utc).isoformat())
                    atomic(path.with_suffix(".json"), renewed)
                else:
                    try:
                        validate_file(p,kind)
                        if validate:
                            validate(p)
                    except Exception:
                        Partial(p).clear()
                        raise
            except (GeoError,json.JSONDecodeError,UnicodeError) as exc:
                # Do not mask explicit refresh, user cancellation, unsafe paths
                # or route selection handled by the OSM provider.
                if (self.refresh or item.get("corrupt") or item["expired"] or item.get("version")!=version
                        or item["bytes"]>self.request["limit"] or kind in ("osm","pbf")
                        or path.with_suffix(".pin").exists()):
                    raise
                check()
                validate_file(path,kind)
                if validate:
                    validate(path)
                reason = "network" if isinstance(exc,NetworkError) else "invalid_response"
                recovery_event("atlas_cache","recovered_stale_"+reason)
                yield path,dict(item,cache="verified_fallback",stale=True,recovery=reason)
                return
            if failures < 0:
                recovery_event("atlas_cache","recovered_probe")
            circuit.unlink(missing_ok=True)
            if info.get("unchanged"):
                yield path, dict(renewed, cache="revalidated", stale=False)
                return
            with TemporaryDirectory(prefix="stage-",dir=self.root) as tmp:
                item = dict(
                    info,
                    key=key,
                    host=host,
                    version=version,
                    sha256=filehash(p, check),
                    created=time.time(),
                    retrieved=datetime.now(timezone.utc).isoformat(),
                    stale=False,
                )
                record = Path(tmp) / "metadata.json"
                record.write_text(json.dumps(item), encoding="utf8")
                others = [self.root / (k + ".blob") for k in self.keys() if k != key]
                others = [v for v in others if v.is_file() and not v.is_symlink()]
                size = sum(v.stat().st_size for v in others) + info["bytes"]
                check()
                eligible = [v for v in others if not v.with_suffix(".pin").exists()]
                if size - sum(v.stat().st_size for v in eligible) > self.limit:
                    raise GeoError("Pinned data exceeds cache budget")
                for other in sorted(eligible, key=lambda v: v.stat().st_mtime):
                    if size <= self.limit:
                        break
                    size -= other.stat().st_size
                    self.remove(other.stem)
                pending = path.with_suffix(".pending")
                replace(record,pending,check)
                replace(p,path,check)
                replace(pending,path.with_suffix(".json"),check)
            yield path, dict(item, cache="download")


def extract(path, folder, check, max_bytes=512 * MB, *, hospital_documents=False):
    """Extract only geodata and sidecars into an empty private directory."""
    if folder.is_symlink() or not folder.is_dir() or any(folder.iterdir()):
        raise GeoError("Use an empty private extraction folder")
    seen = set()
    size = 0
    with zipfile.ZipFile(path) as z:
        if len(z.infolist()) > 4096:
            raise GeoError("Too many archive entries")
        for e in z.infolist():
            check()
            name = e.filename.rstrip("/")
            parts = name.split("/")
            if (
                e.orig_filename != e.filename
                or not name
                or ":" in name
                or "\\" in name
                or any(
                    part in ("", ".", "..")
                    or part.endswith((" ", "."))
                    or re.fullmatch(
                        r"(?i)(con|prn|aux|nul|com[0-9]|lpt[0-9])(\..*)?", part
                    )
                    for part in parts
                )
                or name.casefold() in seen
                or stat.S_ISLNK(e.external_attr >> 16)
                or e.flag_bits & 1
            ):
                raise GeoError("Unsafe archive member")
            seen.add(name.casefold())
            size += e.file_size
            if size > max_bytes or e.file_size > max(1, e.compress_size) * 500:
                raise GeoError("Archive expansion limit")
            target = folder / name
            if (
                e.is_dir()
                or target.suffix.lower()
                not in (".shp .dbf .prj .shx .cpg .geojson .json .gpkg .fgb .kml .csv .xlsx .tif .tiff .pbf" + (" .pdf .html .htm .xml .sdmx .xls" if hospital_documents else "")).split()
            ):
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(e) as src, target.open("xb") as dst:
                while block := src.read(128 * 1024):
                    check()
                    dst.write(block)
