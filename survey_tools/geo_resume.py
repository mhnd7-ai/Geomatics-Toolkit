"""Process-safe when invoked under Cache.locked. Partial payloads are never cache hits."""

from .resilience import replace
import hashlib
import json
import os
import re
import shutil
import time
from tempfile import NamedTemporaryFile

TTL = 48 * 3600


def atomic(path, data):
    with NamedTemporaryFile(dir=path.parent, delete=False, prefix="state-") as f:
        name = f.name
        try:
            f.write(json.dumps(data, allow_nan=False).encode())
            f.flush()
            os.fsync(f.fileno())
        except BaseException:
            f.close()
            os.unlink(name)
            raise
    try:
        replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def cleanup(root):
    for file in root.iterdir():
        if file.is_symlink() or not file.is_file():
            continue
        if file.name.startswith("state-") or (
            re.fullmatch("[a-f0-9]{64}\\.(part|resume)", file.name)
            and time.time() - file.stat().st_mtime > TTL
        ):
            file.unlink()


class Partial:
    def __init__(self, path):
        self.path = path
        self.record = path.with_suffix(".resume")

    def clear(self):
        self.path.unlink(missing_ok=True)
        self.record.unlink(missing_ok=True)

    def restore(self, url, limit, check):
        if self.path.is_symlink() or self.record.is_symlink():
            raise ValueError("Unsafe partial download")
        self.digest = hashlib.sha256()
        self.key = hashlib.sha256(url.encode()).hexdigest()
        try:
            if self.record.stat().st_size > 4096:
                raise ValueError
            r = json.loads(self.record.read_bytes())
            count = r["count"]
            if not (
                r["key"] == self.key
                and 0 <= time.time() - r["time"] <= TTL
                and 0 < count < r["total"] <= limit
                and count <= self.path.stat().st_size
            ):
                raise ValueError
            if not re.fullmatch('"[^"\\r\\n]{0,512}"', r["etag"]):
                raise ValueError
            with self.path.open("rb+") as f:
                f.truncate(count)
                while data := f.read(1024**2):
                    check()
                    self.digest.update(data)
            if self.digest.hexdigest() != r["sha256"]:
                raise ValueError
            return r
        except (FileNotFoundError, ValueError, KeyError, TypeError):
            self.clear()
            self.digest = hashlib.sha256()
            return {}

    def write(self, stream, count, total, etag, modified):
        if not etag or not 0 < count < total:
            return
        stream.flush()
        os.fsync(stream.fileno())
        atomic(
            self.record,
            dict(
                key=self.key,
                count=count,
                total=total,
                time=time.time(),
                etag=etag,
                modified=modified,
                sha256=self.digest.hexdigest(),
            ),
        )


def space(path, size):
    if size > shutil.disk_usage(path.parent).free:
        raise OSError(28, "Insufficient temporary storage")


def proxy_handlers(host):
    """Use the calling thread's QGIS HTTP proxy, never extract account secrets."""
    import sys

    if "qgis.core" not in sys.modules:
        return []
    from qgis.core import QgsNetworkAccessManager, QgsApplication
    from qgis.PyQt.QtNetwork import QNetworkProxy
    from urllib.request import ProxyHandler

    if not QgsApplication.instance():
        return []
    manager = QgsNetworkAccessManager.instance()
    proxy = manager.fallbackProxy()
    if any(("https://" + host + "/").startswith(x) for x in manager.noProxyList() if x):
        return [ProxyHandler({})]
    if proxy.type() in (QNetworkProxy.DefaultProxy, QNetworkProxy.NoProxy):
        return []
    if (
        proxy.type() != QNetworkProxy.HttpProxy
        or proxy.user()
        or not re.fullmatch(r"[a-zA-Z0-9._-]+", proxy.hostName())
    ):
        raise ValueError("Unsupported proxy. Use local data")
    return [ProxyHandler({"https": f"http://{proxy.hostName()}:{proxy.port()}"})]
