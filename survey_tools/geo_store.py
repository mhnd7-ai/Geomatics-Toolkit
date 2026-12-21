"""Bounded HTTPS transport, immutable cache generations and safe ZIP staging."""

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
    "data.humdata.org www.geoboundaries.org geoboundaries.org naturalearth.s3.amazonaws.com download.geofabrik.de overpass-api.de data.worldpop.org esa-worldcover.s3.eu-central-1.amazonaws.com copernicus-dem-30m.s3.amazonaws.com data.hydrosheds.org".split()
)
AGENT = "Geomatics-Toolkit/1.9.0 (+https://github.com/mhnd7-ai/Geomatics-Toolkit)"
MB = 1024**2


class GeoError(ValueError):
    """Diagnostics must not contain raw URLs, query text or local paths."""


def safe_url(url):
    p = urlsplit(url)
    if (
        p.scheme != "https"
        or p.netloc not in HOSTS
        or p.fragment
        or any(c in url for c in "\\\r\n\t ")
    ):
        raise GeoError("Untrusted provider URL")
    return p.hostname


class Throttled(GeoError):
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
    url, path, check, progress, *, limit, connect=12, read=40, retries=2, opener=None
):
    host = safe_url(url)
    opener = opener or build_opener(Redirect(), Transport(read))
    etag = None
    for attempt in range(retries + 1):
        check()
        offset = path.stat().st_size if etag and path.exists() else 0
        headers = {"User-Agent": AGENT, "Accept-Encoding": "identity"}
        if offset:
            headers.update({"Range": f"bytes={offset}-", "If-Range": etag})
        pause = 2**attempt
        try:
            with opener.open(
                Request(url, headers=headers), timeout=connect
            ) as response:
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
                    ):
                        raise GeoError("Invalid resumed response")
                    total = int(match[3])
                elif response.status == 200:
                    offset = 0
                    total = int(h.get("Content-Length", "0"))
                else:
                    raise GeoError("Unexpected HTTP response")
                if total < 0 or total > limit:
                    raise GeoError("Download limit exceeded")
                mime = h.get("Content-Type", "").split(";")[0].strip().lower()
                if mime not in {
                    "application/json",
                    "application/xml",
                    "text/xml",
                    "application/osm3s+xml",
                    "application/osm+xml",
                    "application/geo+json",
                    "application/octet-stream",
                    "application/zip",
                    "application/x-zip-compressed",
                    "binary/octet-stream",
                    "image/tiff",
                    "application/x-protobuf",
                    "text/plain",
                    "application/vnd.geo+json",
                    "application/x-pbf",
                    "application/vnd.openstreetmap.data+pbf",
                }:
                    raise GeoError("Unexpected content type")
                etag = h.get("ETag", "")
                if not etag.startswith('"'):
                    etag = None
                count = offset
                with path.open("ab" if offset else "wb") as stream:
                    while True:
                        check()
                        data = response.read(128 * 1024)
                        if not data:
                            break
                        count += len(data)
                        if count > limit:
                            raise GeoError("Download limit exceeded")
                        stream.write(data)
                        progress(count, total)
                    stream.flush()
                    os.fsync(stream.fileno())
                if not count or total and count != total:
                    raise ConnectionError("Incomplete transfer")
                return dict(
                    bytes=count,
                    modified=h.get("Last-Modified"),
                    etag=etag,
                    content_type=mime,
                )
        except HTTPError as exc:
            exc.close()
            if exc.code not in (408, 429, 500, 502, 503, 504):
                raise GeoError(f"Provider HTTP {exc.code}") from None
            pause = max(pause, delay(exc.headers.get("Retry-After")))
            reason = f"Provider HTTP {exc.code}"
            if exc.headers.get("Retry-After") and (
                pause > 60 or attempt >= retries or host == "overpass-api.de"
            ):
                raise Throttled(reason, pause) from None
        except (URLError, ConnectionError, TimeoutError, http.client.HTTPException):
            reason = "Network unavailable or transfer interrupted"
        if attempt >= retries or pause > 60 or host == "overpass-api.de":
            raise GeoError(reason)
        wait(pause, check)


def validate_file(path, kind):
    with path.open("rb") as f:
        head = f.read(256)
    if kind == "zip":
        if not zipfile.is_zipfile(path):
            raise GeoError("Invalid archive")
    elif kind == "json":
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
        self.limit = max_mb * MB
        self.request = dict(
            limit=min(self.limit, download_mb * MB),
            connect=connect,
            read=read,
            retries=retries,
        )
        self.offline, self.refresh = offline, refresh

    @contextmanager
    def locked(self, check):
        from .recovery import acquire

        for i in range(100):
            check()
            try:
                guard = acquire(self.root)
            except ValueError:
                wait(0.1, check)
            else:
                break
        else:
            raise GeoError("Cache busy")
        with guard:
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

    def inspect(self, key, check):
        if not re.fullmatch("[a-f0-9]{64}", key):
            raise GeoError("Invalid cache key")
        meta = self.root / (key + ".json")
        path = meta.with_suffix(".blob")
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
            return dict(data, stale=age > self.ttl)
        except (OSError, KeyError, TypeError, ValueError):
            return dict(key=key, corrupt=True)

    def keys(self):
        return [
            p.stem
            for p in self.root.glob("*.json")
            if re.fullmatch("[a-f0-9]{64}", p.stem)
        ]

    def remove(self, key):
        if not re.fullmatch("[a-f0-9]{64}", key):
            raise GeoError("Invalid cache key")
        for ext in (".json", ".blob"):
            (self.root / (key + ext)).unlink(missing_ok=True)

    def manage(self, check, clear=None):
        with self.locked(check):
            if clear is not None:
                if clear not in self.keys():
                    raise GeoError("Unknown cache key")
                self.remove(clear)
            return [self.inspect(k, check) for k in self.keys()]

    @contextmanager
    def fetch(self, url, kind, check, progress=lambda n, total: None, *, version=None):
        host = safe_url(url)
        key = hashlib.sha256((kind + " " + url).encode()).hexdigest()
        with self.locked(check):
            path = self.root / (key + ".blob")
            item = self.inspect(key, check)
            if not item.get("corrupt") and (
                self.offline or not (item["stale"] or self.refresh)
            ):
                if item["bytes"] > self.request["limit"]:
                    raise GeoError("Cached dataset exceeds size limit")
                yield path, dict(item, cache="hit")
                return
            if self.offline:
                raise GeoError("Offline cache miss or corruption")
            stamp = self.root / (host + ".rate")
            if stamp.is_symlink():
                raise GeoError("Unsafe rate record")
            if stamp.exists() and stamp.stat().st_mtime > time.time():
                raise GeoError("Provider cooldown. Retry later")
            if stamp.exists():
                wait(
                    min(
                        5,
                        max(
                            0,
                            stamp.stat().st_mtime
                            + (5 if host == "overpass-api.de" else 0.5)
                            - time.time(),
                        ),
                    ),
                    check,
                )
            stamp.touch()
            with TemporaryDirectory(prefix="stage-", dir=self.root) as tmp:
                p = Path(tmp) / "download"
                try:
                    info = transfer(url, p, check, progress, **self.request)
                except Throttled as exc:
                    until = time.time() + min(exc.seconds, 315360000)
                    os.utime(stamp, (until, until))
                    raise
                validate_file(p, kind)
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
                record = p.with_suffix(".json")
                record.write_text(json.dumps(item), encoding="utf8")
                others = [self.root / (k + ".blob") for k in self.keys() if k != key]
                others = [v for v in others if v.is_file() and not v.is_symlink()]
                size = sum(v.stat().st_size for v in others) + info["bytes"]
                check()
                for other in sorted(others, key=lambda v: v.stat().st_mtime):
                    if size <= self.limit:
                        break
                    size -= other.stat().st_size
                    self.remove(other.stem)
                os.replace(p, path)
                os.replace(record, path.with_suffix(".json"))
            yield path, dict(item, cache="download")


def extract(path, folder, check, max_bytes=512 * MB):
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
                e.orig_filename != e.filename or not name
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
                not in ".shp .dbf .prj .shx .cpg .geojson .json .gpkg .fgb .kml .csv .tif .tiff .pbf".split()
            ):
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(e) as src, target.open("xb") as dst:
                while block := src.read(128 * 1024):
                    check()
                    dst.write(block)
