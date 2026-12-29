"""Thread-owned catalog access. Only plain values and WKB cross the GUI boundary."""

import json
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from qgis.core import QgsGeometry, QgsCoordinateTransformContext, QgsVariantUtils
from .geo_catalog import NE, catalog, discover
from .geo_store import GeoError, filehash
from .geo_import import vector, select_file, crs
from .geo_reference import conversion
from .globe import key


def geom(r, *, preview=False):
    g = QgsGeometry()
    if (
        not g.fromWkb(r.get("_preview", r["wkb"]) if preview else r["wkb"])
        and g.isNull()
    ):
        raise GeoError("Invalid geometry")
    return g


def record(g, provider, iso, level, version, ident, name, aliases=(), **meta):
    if g.type() != 2 or g.isEmpty() or not g.boundingBox().isFinite():
        raise GeoError("Polygon geometry required")
    b = g.boundingBox()
    if (
        b.xMinimum() < -180.000001
        or b.xMaximum() > 180.000001
        or b.yMinimum() < -90.000001
        or b.yMaximum() > 90.000001
    ):
        raise GeoError("Outside WGS84")
    # Simplify once during worker-side adaptation, not on each selection signal.
    if g.constGet().nCoordinates() > 1500:
        simple = g.simplify(b.width() / 1200)
        if (
            not simple.isEmpty()
            and simple.type() == 2
            and simple.constGet().nCoordinates() < g.constGet().nCoordinates()
        ):
            meta["_preview"] = bytes(simple.asWkb())
    return dict(
        _bounds=(b.xMinimum(), b.yMinimum(), b.xMaximum(), b.yMaximum()),
        provider=provider,
        iso=iso,
        level=str(level),
        version=version,
        id=str(ident),
        name=name,
        aliases=list(dict.fromkeys([name, ident, *aliases])),
        wkb=bytes(g.asWkb()),
        invalid=not g.isGeosValid(),
        candidate=False,
        **meta,
    )


def fields(f):
    return {
        k.lower(): str(f[k])
        for k in f.fields().names()
        if not QgsVariantUtils.isNull(f[k]) and str(f[k]).strip()
    }


@contextmanager
def archive(cache, url, check, progress, member=None):
    with (
        cache.fetch(url, "zip", check, progress) as (path, receipt),
        TemporaryDirectory() as tmp,
    ):
        p = select_file(
            path,
            Path(tmp),
            dict(archive=True, member=member or Path(url).stem + ".shp"),
            check,
        )
        layer = vector(p, {}, check)
        if layer.crs() != crs(4326):
            raise GeoError("Expected geographic reference")
        try:
            yield layer, receipt
        finally:
            del layer


def contacts(cache, check, progress):
    countries = {}
    entries = []
    errors = []
    try:
        entries, receipt = catalog(cache, check, progress)
        countries = discover(entries)
        if receipt.get("stale"):
            errors.append("Expired geoBoundaries catalog / فهرس منتهي الصلاحية")
    except (GeoError, OSError) as e:
        errors.append(str(e))
    world = []
    try:
        with archive(cache, NE, check, progress) as (layer, receipt):
            if receipt.get("stale"):
                errors.append("Expired Natural Earth / بيانات منتهية الصلاحية")
            for f in layer.getFeatures():
                check()
                v = fields(f)
                iso = v["adm0_a3"]
                item = countries.setdefault(iso, dict(name=v["admin"], levels={}))
                item.update(
                    aliases=list(
                        dict.fromkeys(
                            v[k]
                            for k in v
                            if k.startswith("name")
                            or k in ("admin", "iso_a2", "iso_a3", "abbrev", "formal_en")
                        )
                    ),
                    ar=v.get("name_ar"),
                    continent=v.get("continent"),
                    region=v.get("subregion"),
                    ne=receipt["sha256"],
                )
                world.append(
                    record(
                        f.geometry(),
                        "ne",
                        iso,
                        0,
                        receipt["sha256"],
                        v.get("ne_id", iso),
                        v["admin"],
                        item["aliases"],
                        ar=item["ar"],
                        retrieved=receipt["retrieved"], stale=receipt.get("stale", False),
                        url=NE,
                    )
                )
            del layer
    except (GeoError, OSError) as e:
        errors.append(str(e))
    if not countries:
        raise GeoError(
            "No catalog available. Check offline mode or import local polygons"
        )
    from .globe_index import observe
    try:
        observe(cache, countries, entries, world, check)
    except (OSError, json.JSONDecodeError):
        errors.append("Catalog history unavailable / تعذر قراءة سجل التغييرات")
    return countries, world, errors


def regions(cache, check, progress, iso, level, provider, parent=None, local=None):
    if provider == "local":
        path, idfield, namefield = local
        p = Path(path)
        if not p.is_file():
            raise GeoError("Missing local file")
        layer = vector(p, {}, check)
        version = filehash(p, check)
        url = ""
    else:
        attrs = dict(iso=iso, level=level, provider=provider)
        from .geo_engine import run
        from .automation import Host
        from qgis.core import QgsProcessingFeedback, QgsProcessingContext

        class Feedback(QgsProcessingFeedback):
            def setProgressText(self, value):
                progress(value, None)

        with TemporaryDirectory() as tmp:
            directory = Path(tmp) / "regions"
            layer = run(
                Host(QgsProcessingContext(), Feedback()),
                "boundary",
                directory,
                attrs,
                check,
                store=cache,
            )[0]["layer"]
            info = json.loads((directory / "metadata.json").read_bytes())
            try:
                result = rows(
                    layer,
                    provider,
                    iso,
                    level,
                    info["version"],
                    info["url"],
                    check,
                    parent,
                )
                for r in result:
                    r["stale"] = bool(info["receipt"].get("stale") or info.get("catalog", {}).get("stale"))
                    r["_source_hash"] = info["receipt"]["sha256"]
                    r.update(
                        {
                            k: info[k]
                            for k in (
                                "license",
                                "attribution",
                                "retrieved",
                                "published",
                            )
                        }
                    )
                return result
            finally:
                del layer
    return rows(
        layer,
        provider,
        iso,
        level,
        version,
        url,
        check,
        parent,
        idfield.lower(),
        namefield.lower(),
    )


def rows(
    layer,
    provider,
    iso,
    level,
    version,
    url,
    check,
    parent=None,
    idfield=None,
    namefield=None,
):
    if not layer.isValid() or layer.geometryType() != 2 or not layer.crs().isValid():
        raise GeoError("Referenced polygon layer required")
    t = (
        conversion(layer.crs(), crs(4326), QgsCoordinateTransformContext(), {})
        if layer.crs() != crs(4326)
        else None
    )
    names = {
        "ne": ("adm1_code" if level else "adm0_a3", "name"),
        "gb": ("shapeid", "shapename"),
        "hdx": (f"adm{level}_pcode", f"adm{level}_name"),
        "local": (idfield, namefield),
    }
    fid, label = names[provider]
    seen = set()
    entries = []
    from .globe_review import split_seam, stamp

    zone = split_seam(geom(parent)) if parent else None
    parent_hash = stamp(parent) if parent else None
    valid_parent = zone.isGeosValid() if parent else False
    for f in layer.getFeatures():
        check()
        v = fields(f)
        if fid not in v:
            raise GeoError("Missing stable identifier")
        g = f.geometry()
        if t and int(g.transform(t)):
            raise GeoError("Coordinate transformation unavailable")
        uncertain = False
        if parent:
            g = split_seam(g)
            code = (
                v.get(f"adm{level - 1}_pcode")
                if provider == "hdx"
                and parent["provider"] == provider
                and parent["version"] == version
                else None
            )
            if code and code != parent["id"]:
                continue
            if not code and (not zone.intersects(g) or zone.touches(g)):
                continue
            uncertain = not (code and valid_parent and g.isGeosValid() and zone.contains(g))
        entry = record(
            g,
            provider,
            iso,
            str(level),
            version,
            v[fid],
            v.get(label, v[fid]),
            [
                v[k]
                for k in v
                if k.startswith(("name", "shape", "adm" + str(level) + "_name"))
                or k in ("region", "abbrev", "iso_3166_2", "geonunit", "gn_name")
            ],
            ar=v.get("name_ar"),
            url=url,
            term=v.get("type_en"),
            parent=parent["id"] if parent else None,
        )
        if parent:
            entry.update(_parent_key=key(parent), _parent_hash=parent_hash, _source_candidate=uncertain)
            entry["relation"] = "code" if code else "spatial"
            if valid_parent and not entry["invalid"] and zone.contains(g):
                entry["share"] = 1.0
            elif valid_parent and not entry["invalid"]:
                entry["share"] = area_share(g, zone)
                if entry["share"] <= 0 and not code:
                    continue
            else:
                entry["share"] = None
        entry["candidate"] = uncertain
        if key(entry) in seen:
            raise GeoError("Ambiguous source identifier")
        seen.add(key(entry))
        entries.append(entry)
    return entries


def area_share(child, parent):
    """Ratio of ellipsoidal areas for polygon clipping in WGS84."""
    from qgis.core import QgsDistanceArea

    d = QgsDistanceArea()
    d.setSourceCrs(crs(4326), QgsCoordinateTransformContext())
    d.setEllipsoid("WGS84")
    part = child.intersection(parent)
    if part.lastError():
        raise GeoError("Cannot evaluate overlap")
    total = abs(d.measureArea(child))
    if not total:
        raise GeoError("Empty surface")
    return min(1.0, abs(d.measureArea(part)) / total)


def inspect_cache(cache, check):
    import hashlib
    from .geo_catalog import REGIONS, GB, PLACES, HDX
    from .globe import REFERENCE

    labels = {
        hashlib.sha256((kind + " " + url).encode()).hexdigest(): name
        for kind, url, name in [
            ("json", GB, "geoBoundaries"),
            ("zip", NE, "Natural Earth ADM0"),
            ("zip", REGIONS, "Natural Earth ADM1"),
            ("zip", HDX, "HDX"),
            ("zip", PLACES, "Natural Earth places"),
            *(("zip", url, "Natural Earth " + name) for name, url in REFERENCE.items()),
        ]
    }
    results = cache.manage(check)
    for item in results:
        item["dataset"] = labels.get(item["key"], item.get("host", ""))
        file = cache.root / (item["key"] + ".blob")
        if file.is_file():
            item["access"] = file.stat().st_atime
    for p in cache.root.glob("*.resume"):
        if not p.is_symlink() and p.stat().st_size < 4096:
            try:
                state = json.loads(p.read_bytes())
                results.append(
                    dict(
                        partial=True,
                        key=p.stem,
                        bytes=state["count"],
                        total=state["total"],
                    )
                )
            except (OSError, ValueError, KeyError, TypeError):
                continue
    return results
