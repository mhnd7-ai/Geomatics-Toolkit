"""Memory profiles, disk-backed identities and bounded processed snapshot reuse."""

from .resilience import replace
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib, json, shutil, sqlite3
from .geo_store import GeoError, filehash, MB
from .geo_resume import space

PROFILES = {
    "low": (32, 256),
    "balanced": (96, 1024),
    "high": (256, 4096),
    "custom": (64, 512),
}


def budget(o):
    name = o.get("profile", "balanced")
    if name not in PROFILES:
        raise GeoError("Unknown resource profile")
    mb, n = PROFILES[name]
    mb, n = o.get("memory_mb", mb), o.get("chunk", n)
    if type(mb) != int or not 8 <= mb <= 1024 or type(n) != int or not 1 <= n <= 16384:
        raise GeoError("Invalid memory or chunk limit")
    return mb, n


@contextmanager
def identities(o):
    """An empty SQLite filename creates a private temporary disk database."""
    mb, n = budget(o)
    db = sqlite3.connect("")
    try:
        db.execute(f"pragma cache_size={-mb * 256}")
        db.execute("pragma journal_mode=OFF")
        db.execute("create table seen (k blob primary key) without rowid")
        small = set()

        def repeated(token):
            nonlocal small
            if small is not None:
                if token in small:
                    return True
                if len(small) < min(mb * 2048, n * 128):
                    small.add(token)
                    return False
                db.executemany("insert into seen values(?)", ((k,) for k in small))
                small = None
            return (
                db.execute("insert or ignore into seen values(?)", (token,)).rowcount
                == 0
            )

        yield repeated
    finally:
        db.close()


def copy(src, dst, check):
    space(dst, src.stat().st_size)
    with src.open("rb") as inp, dst.open("xb") as out:
        while block := inp.read(MB):
            check()
            out.write(block)


def snapshot(cache, receipt, options, folder, check, build):
    """Called inside the PBF cache lock. Derived files are immutable and expendable."""
    from qgis.core import Qgis
    from osgeo import gdal

    options = {k: v for k, v in options.items() if k != "cache"}
    key = hashlib.sha256(
        json.dumps(
            [
                "sites-v1",
                Qgis.QGIS_VERSION,
                gdal.VersionInfo(),
                receipt["sha256"],
                options,
            ],
            sort_keys=True,
        ).encode()
    ).hexdigest()
    target = cache.root / ("derived-" + key)
    if target.is_symlink():
        raise GeoError("Unsafe derivative")
    if target.is_dir() and not cache.refresh:
        try:
            index = json.loads((target / "index.json").read_bytes())
            if (
                not isinstance(index, dict)
                or not isinstance(index.get("outputs"), dict)
                or "data" not in index["outputs"]
                or index.get("source") != receipt["key"]
                or not isinstance(index.get("result"), dict)
            ):
                raise ValueError
            for stem, info in index["outputs"].items():
                if stem not in {
                    "data",
                    "Point",
                    "MultiPolygon",
                    "MultiLineString",
                    "GeometryCollection",
                }:
                    raise ValueError
                src = target / (stem + ".gpkg")
                if src.is_symlink() or filehash(src, check) != info["sha256"]:
                    raise ValueError
        except (ValueError, KeyError, TypeError, OSError):
            shutil.rmtree(target)
        else:
            for stem in index["outputs"]:
                copy(target / (stem + ".gpkg"), folder / (stem + ".gpkg"), check)
            return dict(index["result"], processed_cache="hit")
    result = build()
    payloads = {p.stem: dict(sha256=filehash(p, check)) for p in folder.glob("*.gpkg")}
    size = sum(p.stat().st_size for p in folder.glob("*.gpkg"))
    if size > cache.limit // 4:
        return dict(result, processed_cache="oversize")
    try:
        with TemporaryDirectory(prefix="stage-", dir=cache.root) as tmp:
            stage = Path(tmp) / "entry"
            stage.mkdir()
            for stem in payloads:
                copy(folder / (stem + ".gpkg"), stage / (stem + ".gpkg"), check)
            (stage / "index.json").write_text(
                json.dumps(
                    dict(result=result, outputs=payloads, source=receipt["key"])
                ),
                encoding="utf8",
            )
            others = [
                p
                for p in cache.root.glob("derived-*")
                if p.is_dir() and not p.is_symlink()
            ]
            for p in sorted(others, key=lambda p: p.stat().st_mtime, reverse=True):
                size += sum(f.stat().st_size for f in p.glob("*.gpkg"))
                if size > cache.limit // 4 or p == target:
                    shutil.rmtree(p)
            replace(stage, target)
    except OSError:
        return dict(result, processed_cache="unavailable")
    return dict(result, processed_cache="built")
