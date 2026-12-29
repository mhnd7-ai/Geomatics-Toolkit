"""Profile-local census snapshots. Only fully reopened generations become active."""
import csv
import json
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory
import time

from .census_refresh import discover, irish
from .census_recovery import verified
from .geo_resume import atomic
from .geo_store import filehash, GeoError, MB
from .national import CAPMAS, EDITIONS, counts, egypt_publication
from .recovery import acquire
from .resilience import record, replace


def key(scope):
    return "-".join(map(str,scope))


def read_state(folder):
    try:
        path = folder/"state.json"
        if path.is_symlink() or path.stat().st_size>4096:
            return {}
        result = json.loads(path.read_bytes())
        return result if isinstance(result,dict) else {}
    except (OSError,ValueError):
        return {}


def due(state,hours,now):
    last = state.get("checked",0)
    return hours in (6,24,168) and (type(last) not in (int,float) or not 0<last<=now or now-last>=3600*hours)


def validate(folder,requested,check):
    check()
    if folder.is_symlink() or not folder.is_dir():
        raise ValueError("Missing snapshot")
    if any((folder/name).is_symlink() for name in ("source.json","counts.csv","raw")):
        raise ValueError("Linked snapshot")
    meta = json.loads((folder/"source.json").read_bytes())
    scope = tuple(meta["scope"])
    if len(scope)!=3 or scope[:2]!=requested[:2] or scope[2]<requested[2]:
        raise ValueError("Wrong scope")
    raw = folder/"raw"
    if raw.stat().st_size>16*MB or filehash(raw,check)!=meta["sha256"]:
        raise ValueError("Changed source")
    if scope[0]!="IRL" and meta["sha256"]!=EDITIONS[scope][2]:
        raise ValueError("Unapproved edition")
    if scope[0]=="IRL":
        latest,values = irish(json.loads(raw.read_bytes()),scope[2])
        if scope[2]!=latest:
            raise ValueError("Wrong year")
    else:
        values = counts(raw,scope,check)
    if scope[0]=="EGY":
        pdf = folder/"egypt-in-numbers2018.pdf"
        if pdf.is_symlink() or filehash(pdf,check)!="aecf49bb0dfc603fabe347bfbad160c093380978fa985bf432ed57f958e0c90f":
            raise ValueError("Changed publication")
    with (folder/"counts.csv").open(encoding="utf-8",newline="") as stream:
        rows = csv.reader(stream)
        if next(rows,None)!=["code","year","official","worldpop","ghsl","gpw"]:
            raise ValueError("Header changed")
        for code,n in sorted(values.items()):
            check()
            if next(rows,None)!=[code,str(scope[2]),str(n),"","",""]:
                raise ValueError("Export mismatch")
        if next(rows,None) is not None:
            raise ValueError("Extra records")
    return scope[2],len(values)


def update(root,requested,check):
    folder = root/key(requested)
    if folder.is_symlink():
        raise ValueError("Invalid monitor folder")
    folder.mkdir(parents=True,exist_ok=True)
    with acquire(folder):
        return _update(folder,requested,check)


def _update(folder,requested,check):
    history = sorted((p for p in folder.iterdir() if re.fullmatch(r"v[0-9]{19}",p.name)
                      and not p.is_symlink() and p.is_dir()),reverse=True)
    state = dict(checked=int(time.time()),status="failed",active=None,freshness="unknown")
    valid = []
    for entry in history:
        try:
            year,n = validate(entry,requested,check)
        except InterruptedError:
            raise
        except (ValueError,OSError,KeyError,TypeError,IndexError,AttributeError,csv.Error):
            continue
        if not valid:
            state.update(active=entry.name,year=year,regions=n,status="restored")
        valid.append(entry)
    try:
        with TemporaryDirectory(dir=folder) as work:
            stage = Path(work)/"candidate"
            stage.mkdir()
            scope,discovery = discover(requested,EDITIONS,stage,check)
            if discovery.get("status") in ("temporary", "permanent", "throttled"):
                state["discovery_error"] = discovery["status"]
            state["signal"] = discovery.get("observed",discovery["latest"])
            unconfirmed = discovery.get("latest") is None
            if discovery.get("status") == "throttled" or (unconfirmed and (valid or scope!=requested)):
                raise ValueError("Unconfirmed census date")
            dynamic = scope[0]=="IRL" and not unconfirmed
            if dynamic and scope[2] < requested[2]:
                raise ValueError("Unconfirmed census date")
            if state.get("year",0)>scope[2]:
                raise ValueError("Refusing an older year")
            raw = stage/"raw"
            mode = "live"
            _,url,digest,_ = EDITIONS[requested if scope[0]=="IRL" else scope]
            if dynamic:
                replace(stage/"cso.json",raw,check)
                _,values = irish(json.loads(raw.read_bytes()),scope[2])
            else:
                if scope[0]=="EGY":
                    info = egypt_publication(stage,check)
                    if info["status"]=="unavailable":
                        raise GeoError("No verified publication")
                    retrieval = info["retrieval"]
                    raw.write_bytes("".join(f"EG-{k},{v}\n" for k,v in CAPMAS.items()).encode("ascii"))
                else:
                    retrieval = verified(url,raw,digest,check,4*MB)
                mode = retrieval["mode"]
                url = retrieval.get("selected",url)
                values = counts(raw,scope,check)
            with (stage/"counts.csv").open("w",encoding="utf-8",newline="") as stream:
                writer = csv.writer(stream)
                writer.writerow(["code","year","official","worldpop","ghsl","gpw"])
                for code,n in sorted(values.items()):
                    writer.writerow([code,scope[2],n,"","",""])
            if unconfirmed:
                discovery["retrieval"] = mode
                mode = "fixed-only"
                state["fault"] = "unconfirmed year"
            freshness = "unknown" if unconfirmed else "historical" if mode=="verified-cache" else "catalogue match"
            atomic(stage/"source.json",dict(scope=scope,url=url,mode=mode,discovery=discovery,freshness=freshness,
                                             sha256=filehash(raw,check)))
            year,n = validate(stage,requested,check)
            check()
            target = folder/("v"+str(time.time_ns()))
            replace(stage,target,check)
            try:
                validate(target,requested,check)
            except Exception:
                shutil.rmtree(target,ignore_errors=True)
                raise
            state.update(status=mode,freshness=freshness,active=target.name,year=year,regions=n)
            valid.insert(0,target)
    except InterruptedError:
        raise
    except (ValueError,KeyError,IndexError,TypeError,AttributeError,csv.Error,OSError) as exc:
        state["fault"] = "transport" if isinstance(exc,GeoError) else "storage" if isinstance(exc,OSError) else "contract"
        if state.get("discovery_error"):
            state["fault"] = state["discovery_error"]
        record("monitor","recovered_snapshot" if valid else "failed")
    atomic(folder/"state.json",state)
    for obsolete in valid[2:]:
        if all(p.is_file() and p.name in {"raw","source.json","counts.csv","egypt-in-numbers2018.pdf"} for p in obsolete.iterdir()):
            shutil.rmtree(obsolete,ignore_errors=True)
    return state
