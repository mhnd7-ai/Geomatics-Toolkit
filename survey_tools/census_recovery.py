"""Recover verified fixed editions only. Never cache a failed transfer."""
from .resilience import replace, record as recovery_event
from pathlib import Path
from tempfile import TemporaryDirectory

from .publisher_routes import alternatives
from .geo_store import GeoError, Throttled, default_root, filehash, transfer, MB


def verified(url,path,digest,check,limit,root=None,*,cache_only=False):
    root = root if root is not None else default_root()/"census"
    cached = root/digest
    if path.exists() or path.is_symlink():
        raise FileExistsError("Staging file already exists")
    report = dict(mode="live")
    failure = GeoError("Catalogue throttled. No verified archive available.") if cache_only else None
    routes = [] if cache_only else [url]
    obtained = False
    for index,route in enumerate(routes):
        check()
        with TemporaryDirectory(dir=path.parent) as work:
            candidate = Path(work)/"response"
            try:
                transfer(route,candidate,check,lambda *_:check(),limit=limit,read=90)
                if filehash(candidate,check)!=digest:
                    raise GeoError("Provider file changed")
            except GeoError as error:
                if not index:
                    failure = error
                    report["fault"] = "digest" if str(error)=="Provider file changed" else "transfer"
                    if not isinstance(error,Throttled):
                        try:
                            routes.extend(alternatives(url,digest,work,transfer,check))
                        except (ValueError,TypeError,KeyError,IndexError):
                            report["discovery"] = "unavailable"
                if isinstance(error,Throttled):
                    break
                continue
            replace(candidate,path,check)
            obtained = True
            if index:
                report.update(mode="alternative",selected=route)
                recovery_event("census","recovered_publisher_route")
            break
    if not obtained:
        check()
        if not cached.is_file() or cached.is_symlink() or cached.stat().st_size>limit:
            raise failure
        copy(cached,path,check,limit)
        if filehash(path,check)!=digest:
            path.unlink()
            raise GeoError("Provider and cached copies failed verification") from failure
        recovery_event("census","recovered_verified_cache")
        return dict(report,mode="verified-cache",reason=str(failure))
    try:
        root.mkdir(parents=True,exist_ok=True)
        with TemporaryDirectory(dir=root) as work:
            tmp = Path(work)/"verified"
            copy(path,tmp,check,limit)
            replace(tmp,cached)
    except OSError:
        return dict(report,cache_write=False)
    return dict(report,cache_write=True)


def copy(source,dest,check,limit):
    with source.open("rb") as stream, dest.open("xb") as out:
        while block:=stream.read(MB):
            check()
            limit -= len(block)
            if limit<0:
                raise GeoError("File too large")
            out.write(block)
