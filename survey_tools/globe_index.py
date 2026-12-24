"""Profile-local catalog observations and searchable administrative names."""
from collections import Counter, defaultdict
from contextlib import closing
from copy import copy
import hashlib
import json
from pathlib import Path
import re
import sqlite3
from tempfile import TemporaryDirectory

from .geo_catalog import GB, HDX, NE, REGIONS, PROVIDERS
from .geo_resume import atomic
from .geo_store import GeoError
from .globe import fold


def source_key(kind, url):
    return hashlib.sha256((kind + " " + url).encode()).hexdigest()


def observe(cache, countries, entries, world, check):
    """Only advance the snapshot of a provider that actually responded."""
    owners = defaultdict(set)
    aliases = defaultdict(set)
    current = {}
    active = set()
    counts = Counter((r["boundaryISO"], r["boundaryType"]) for r in entries)
    for r in entries:
        check()
        active.add("gb")
        iso, level = r["boundaryISO"], r["boundaryType"]
        ident = str(r["boundaryID"])
        owners["gb", ident].add((iso, level))
        current[f"gb/{iso}/{level}"] = ident
        if counts[iso, level] > 1:
            countries[iso]["levels"].pop(level, None)
            countries[iso].setdefault("issues", []).append("duplicate / تكرار " + level)
            current.pop(f"gb/{iso}/{level}", None)
    for r in world:
        active.add("ne")
        owners["ne", r["id"]].add((r["iso"], "ADM0"))
        current["ne/" + r["iso"] + "/ADM0"] = r["id"]
    for iso, data in countries.items():
        data["aliases"] = [a for a in data.get("aliases", []) if str(a).strip() not in ("", "-99")]
        for alias in (iso, data["name"], *data.get("aliases", [])):
            if fold(alias) and str(alias) != "-99":
                aliases[fold(alias)].add(iso)
    for (provider, ident), pairs in owners.items():
        if len(pairs) > 1:
            for iso, level in pairs:
                countries[iso].setdefault("issues", []).append(
                    f"{provider} {level} shared ID / كود مشترك {ident}"
                )
                if provider == "gb":
                    countries[iso]["levels"].pop(level, None)
    for name, codes in aliases.items():
        if len(codes) > 1:
            for iso in codes:
                countries[iso].setdefault("issues", []).append(
                    name + " → " + ", ".join(sorted(codes))
                )
    with cache.locked(check):
        cached = set(cache.keys())
        for entry in entries:
            iso, adm = entry["boundaryISO"], entry["boundaryType"]
            if (adm in countries[iso]["levels"]
                    and source_key("geojson", entry["gjDownloadURL"]) in cached):
                countries[iso].setdefault("cached_levels", []).append(adm)
        path = cache.root / "country-history-v1.json"
        if path.is_symlink():
            raise GeoError("Invalid catalog history")
        doc = json.loads(path.read_bytes()) if path.exists() else {}
        if (not isinstance(doc, dict) or not isinstance(doc.get("ids", {}), dict)
                or any(k.count("/") != 2 for k in doc.get("ids", {}))
                or not isinstance(doc.get("changes", []), list)
                or any(not isinstance(row, list) or len(row) != 3 or not isinstance(row[0], str)
                       or row[0].count("/") != 2 for row in doc.get("changes", []))):
            raise OSError("Invalid history")
        previous = doc.get("ids", {})
        changes = doc.get("changes", [])
        known = {k.split("/")[0] for k in previous}
        for k in sorted(set(previous) | set(current)):
            check()
            provider, iso, level = k.split("/")
            if provider not in active:
                current[k] = previous[k]
                continue
            old, new = previous.get(k), current.get(k)
            if old != new and (old or provider in known):
                changes.append([k, old, new])
        check()
        atomic(path, dict(ids=current, changes=changes[-2000:]))
    for k, old, new in changes[-2000:]:
        provider, iso, level = k.split("/")
        if iso in countries:
            countries[iso].setdefault("changes", []).append(
                f"{provider} {level}: {old or '—'} → {new or '—'}"
            )


def sources(cache, check):
    """Resolve supported files only through the current cached catalog."""
    found = [(source_key("zip", NE), "ne", "", 0, Path(NE).stem + ".shp"),
             (source_key("zip", REGIONS), "ne", "", 1, Path(REGIONS).stem + ".shp")]
    coverage = PROVIDERS["hdx"].coverage
    found.extend((source_key("zip", HDX), "hdx", coverage, n,
                  f"{coverage.lower()}_admin{n}.geojson")
                 for n in range(4))
    cat = source_key("json", GB)
    info = cache.inspect(cat, check)
    if not info.get("corrupt") and info["bytes"] <= cache.request["limit"]:
        rows = json.loads((cache.root / (cat + ".blob")).read_text(encoding="utf-8-sig"))
        if not isinstance(rows, list) or not all(
            isinstance(r, dict) and all(isinstance(r.get(k), str) and r[k]
                for k in ("boundaryISO", "boundaryType", "boundaryID", "gjDownloadURL"))
            for r in rows
        ):
            raise GeoError("Invalid cached catalog")
        counts = Counter((r["boundaryISO"], r["boundaryType"]) for r in rows)
        ids = Counter(r["boundaryID"] for r in rows)
        for r in rows:
            iso, adm = r["boundaryISO"], r["boundaryType"]
            if (counts[iso, adm] == ids[r["boundaryID"]] == 1
                    and re.fullmatch("ADM[0-5]", adm)):
                found.append((source_key("geojson", r["gjDownloadURL"]), "gb",
                              iso, int(adm[-1]), ""))
    return found


def features(path, check):
    """Avoid the QGIS OGR connection pool holding locks on disposable cache files."""
    from osgeo import gdal, ogr, osr
    from .geo_import import FORMATS

    ds = gdal.OpenEx(str(path), gdal.OF_VECTOR, allowed_drivers=FORMATS[path.suffix.lower()])
    if not ds or ds.GetLayerCount() != 1:
        raise GeoError("Expected one boundary layer")
    layer = ds.GetLayer(0)
    crs = layer.GetSpatialRef()
    expected = osr.SpatialReference()
    expected.ImportFromEPSG(4326)
    if crs:
        expected.SetAxisMappingStrategy(crs.GetAxisMappingStrategy())
    if (not crs or not crs.IsSame(expected)
            or ogr.GT_Flatten(layer.GetGeomType()) not in (ogr.wkbPolygon, ogr.wkbMultiPolygon)):
        raise GeoError("Unexpected boundary layer")
    try:
        for feature in layer:
            check()
            values = {k.lower(): str(v) for k, v in feature.items().items()
                      if v is not None and str(v).strip()}
            yield feature, values
    finally:
        feature = layer = ds = None


def labels(v, provider, iso, level):
    country = iso or v.get("adm0_a3")
    if provider == "gb":
        ident, title = v.get("shapeid"), v.get("shapename")
    elif provider == "hdx":
        ident, title = v.get(f"adm{level}_pcode"), v.get(f"adm{level}_name")
    elif level:
        ident, title = v.get("adm1_code"), v.get("name")
    else:
        ident, title = v.get("ne_id", country), v.get("admin")
    aliases = [value for k, value in v.items()
               if k.startswith(("name", "shape", f"adm{level}_name"))
               or k in ("iso_a2", "iso_a3", "abbrev", "formal_en", "gn_name",
                        f"adm{level-1}_pcode")]
    return country, ident, title or ident, aliases


def names(path, provider, iso, level, member, check):
    from .geo_import import select_file

    with TemporaryDirectory() as tmp:
        if member:
            path = select_file(path, Path(tmp), dict(archive=True, member=member), check)
        for _, v in features(path, check):
            country, ident, title, aliases = labels(v, provider, iso, level)
            if not country or not ident:
                continue
            words = {fold(a) for a in [ident, country, title, *aliases]}
            yield country, ident, title, " " + " ".join(sorted(words)) + " "


def index_path(cache):
    path = cache.root / "atlas-names-v1.sqlite"
    if any(Path(str(path) + suffix).is_symlink() for suffix in ("", "-wal", "-shm", "-journal")):
        raise GeoError("Unsafe index path")
    return path


def clear(cache, check):
    with cache.locked(check):
        index_path(cache).unlink(missing_ok=True)


def search(cache, query, check, progress):
    q = fold(query)
    if not q or len(q) > 128:
        raise GeoError("Enter a name or code / اكتب اسم أو كود")
    with cache.locked(check), closing(sqlite3.connect(index_path(cache))) as db, db:
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("CREATE TABLE IF NOT EXISTS source (slot TEXT PRIMARY KEY, digest TEXT)")
        db.execute("CREATE TABLE IF NOT EXISTS place (slot TEXT, provider TEXT, iso TEXT, "
                   "level INTEGER, ident TEXT, title TEXT, words TEXT)")
        db.execute("CREATE INDEX IF NOT EXISTS by_slot ON place(slot)")
        old = dict(db.execute("SELECT slot,digest FROM source"))
        alive, files = set(), {}
        for k, provider, iso, level, member in sources(cache, check):
            check()
            path = cache.root / (k + ".blob")
            if not path.is_file() or path.is_symlink():
                continue
            if k not in files:
                files[k] = cache.inspect(k, check)
            info = files[k]
            if info.get("corrupt") or info["bytes"] > cache.request["limit"]:
                continue
            slot = f"{k}:{provider}:{iso}:{level}"
            alive.add(slot)
            if old.get(slot) == info["sha256"]:
                continue
            progress(f"{provider} {iso} ADM{level}", None)
            db.execute("DELETE FROM place WHERE slot=?", (slot,))
            for country, ident, title, words in names(path, provider, iso, level, member, check):
                db.execute("INSERT INTO place VALUES (?,?,?,?,?,?,?)",
                           (slot, provider, country, level, ident, title, words))
            db.execute("INSERT OR REPLACE INTO source VALUES (?,?)", (slot, info["sha256"]))
        for slot in old.keys() - alive:
            db.execute("DELETE FROM place WHERE slot=?", (slot,))
            db.execute("DELETE FROM source WHERE slot=?", (slot,))
        check()
        hits = list(db.execute(
            """SELECT provider,iso,level,ident,title,digest FROM place JOIN source USING(slot)
               WHERE instr(words,?)>0
               ORDER BY CASE WHEN instr(words,?) THEN 0 WHEN instr(words,?) THEN 1 ELSE 2 END,
                        iso,level,title,ident LIMIT 101""", (q, " "+q+" ", " "+q)))
        check()
        return hits


def resolve(cache, hit, check, progress):
    from qgis.core import QgsGeometry
    from .globe_data import record
    from .geo_engine import boundary
    from .geo_catalog import validate

    provider, iso, level, ident, title, digest = hit
    local = copy(cache)
    local.offline, local.refresh = True, False
    if provider not in ("gb", "ne", "hdx"):
        raise GeoError("Unsupported index source")
    options = dict(provider=provider, iso=iso, level=level, id=ident)
    validate(options)
    info = PROVIDERS[provider].metadata()

    def read(path):
        if info["receipt"]["sha256"] != digest:
            raise GeoError("Source changed. Search again / أعد البحث")
        matches = []
        for feature, v in features(path, check):
            country, code, name, aliases = labels(v, provider, "" if provider == "ne" else iso, level)
            if country != iso or code != ident:
                continue
            shape = feature.GetGeometryRef()
            g = QgsGeometry()
            if shape is not None:
                g.fromWkb(bytes(shape.ExportToWkb()))
            if g.isNull():
                raise GeoError("Missing boundary geometry")
            if not (provider == "ne" and level == 0) and not g.isMultipart():
                if not g.convertToMultiType():
                    raise GeoError("Cannot normalize boundary geometry")
            matches.append(record(
                g, provider, iso, level, info["version"] or digest, ident, name, aliases,
                ar=v.get("name_ar"), url=info["url"], _source_hash=digest,
                **{k: info[k] for k in ("license", "attribution", "published", "retrieved")}
            ))
        if len(matches) != 1 or matches[0]["name"] != title:
            raise GeoError("Index changed or ambiguous. Search again / أعد البحث")
        return matches

    return boundary(local, None, options, info, None, check, progress, consume=read)
