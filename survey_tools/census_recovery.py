"""Recover verified fixed editions only. Never cache a failed transfer."""
from .resilience import replace, record as recovery_event
from pathlib import Path
from tempfile import TemporaryDirectory

from .geo_store import GeoError, default_root, filehash, transfer, MB


def verified(url,path,digest,check,limit,root=None):
    root = root if root is not None else default_root()/"census"
    cached = root/digest
    with TemporaryDirectory(dir=path.parent) as work:
        candidate = Path(work)/"response"
        try:
            transfer(url,candidate,check,lambda *_:check(),limit=limit,read=90)
            if filehash(candidate,check)!=digest:
                raise GeoError("Provider file changed")
        except GeoError as failure:
            check()
            if not cached.is_file() or cached.is_symlink() or cached.stat().st_size>limit:
                raise
            copy(cached,path,check,limit)
            if filehash(path,check)!=digest:
                path.unlink()
                raise GeoError("Provider and cached copies failed verification") from failure
            recovery_event("census","recovered_verified_cache")
            return dict(mode="verified-cache",reason=str(failure))
        replace(candidate,path,check)
    try:
        root.mkdir(parents=True,exist_ok=True)
        with TemporaryDirectory(dir=root) as work:
            tmp = Path(work)/"verified"
            copy(path,tmp,check,limit)
            replace(tmp,cached)
    except OSError:
        return dict(mode="live",cache_write=False)
    return dict(mode="live",cache_write=True)


def copy(source,dest,check,limit):
    with source.open("rb") as stream, dest.open("xb") as out:
        while block:=stream.read(MB):
            check()
            limit -= len(block)
            if limit<0:
                raise GeoError("File too large")
            out.write(block)
