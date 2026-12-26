"""Profile-only session state and verified group checkpoints."""
import hashlib
import json
from pathlib import Path
from .geo_store import GeoError, filehash
from .globe import decode, key, review
from .globe_data import geom, record

FIELDS = ("region", "member", "units", "period", "variable", "field", "value", "output")


def fingerprint(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, allow_nan=False).encode()).hexdigest()


def inputs(path, check):
    if not path:
        return None
    p = Path(path)
    if not p.is_absolute() or not p.is_file():
        raise GeoError("Choose the original local input")
    files = [p]
    if p.suffix.lower() == ".shp":
        files.extend(q for q in p.parent.iterdir() if q.stem == p.stem
                     and q.suffix.lower() in (".dbf", ".shx", ".prj", ".cpg", ".qpj"))
    if Path(str(p) + "-wal").exists():
        raise GeoError("Close active database before checkpointing")
    return {q.suffix.lower(): filehash(q, check) for q in files}


def save_session(preset, rows, fields, path, check):
    review(rows)
    local = []
    for r in rows:
        check()
        if r["provider"] == "local":
            metadata = {k: v for k, v in r.items() if k not in ("wkb", "_preview", "_bounds")}
            local.append([key(r), metadata, r["wkb"].hex()])
    doc = dict(preset=preset, local=local, fields=fields, path=path, digest=inputs(path, check))
    if len(json.dumps(doc)) > 4194304:
        raise GeoError("Profile session exceeds 4 MiB")
    return doc


def restore_session(doc, path, check):
    preset = decode(json.dumps(doc["preset"]))
    if inputs(path, check) != doc["digest"]:
        raise GeoError("Local file changed / الملف المحلي اتغير")
    rows = {}
    for ref, metadata, raw in doc["local"]:
        check()
        if ref[0] != "local" or list(ref) not in preset["regions"]:
            raise GeoError("Unexpected local selection")
        data = bytes.fromhex(raw)
        if ref[2] == "drawn" and hashlib.sha256(data).hexdigest() != ref[3]:
            raise GeoError("Drawing checksum mismatch")
        row = record(geom(dict(wkb=data)), *ref, metadata["name"])
        for k, v in metadata.items():
            if k == "parent_review":
                continue
            if k not in row or k in ("aliases", "candidate"):
                row[k] = v
        if row.get("_parent_key"):
            row["_parent_key"] = tuple(row["_parent_key"])
            row["candidate"] = row.get("_source_candidate", True)
        if row["invalid"]:
            raise GeoError("Invalid saved polygon")
        rows[key(row)] = row
    return rows


def signature(rows, opts, check):
    settings = dict(opts)
    path = settings.pop("input", "")
    if settings.get("source") not in ("local", "local_osm", "climate", "hydrosheds"):
        path = ""
    selected = []
    for r in rows:
        check()
        entry = [key(r), r["name"], hashlib.sha256(r["wkb"]).hexdigest()]
        if r.get("parent") or r.get("_parent_key") or r.get("parent_review") or r.get("candidate"):
            entry.append({k: r.get(k) for k in (
                "parent", "_parent_key", "_parent_hash", "parent_review",
                "candidate", "_source_candidate", "relation", "share",
            )})
        selected.append(entry)
    return fingerprint(["groups/1", settings, selected, inputs(path, check)])


def inventory(folder, check):
    if folder.is_symlink() or not folder.is_dir():
        raise GeoError("Missing checkpoint folder")
    files = {}
    for p in folder.rglob("*"):
        check()
        if p.is_symlink():
            raise GeoError("Linked checkpoint file")
        if p.is_file():
            files[p.relative_to(folder).as_posix()] = filehash(p, check)
    return fingerprint(files)


def reuse(folder, digest, check):
    if not digest or inventory(folder, check) != digest:
        raise GeoError("Completed group changed. Choose new output / تغيّرت النتائج")
    summary = folder / "complete/summary.json"
    if summary.stat().st_size > 16777216:
        raise GeoError("Large summary")
    parts = json.loads(summary.read_bytes())
    for part in parts:
        name = part["name"]
        if not name or name in (".", "..") or any(c in name for c in "/\\:"):
            raise GeoError("Invalid layer name")
    return parts
