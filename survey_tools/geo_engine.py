"""File-backed global atlas operations shared by Processing and version-1 workflows."""

import json
from pathlib import Path
from datetime import datetime, timezone
from tempfile import TemporaryDirectory
from functools import partial

from . import geo_catalog as cat
from .geo_store import Cache, GeoError, filehash
from .geo_import import save, vector, quality, select_file, raster
from .geo_spatial import spatial
from .geo_osm import collect, representatives
from .pages import collection

SOURCES = {"import", "quality", "raster"}
LAYERS = {"import", "boundary", "osm", "spatial", "hydro"}
ACTIONS = SOURCES | LAYERS | {"discover", "cache"}


def registry(host):
    from .workflow import Operation

    result = {}
    for name in sorted(ACTIONS - {"cache"}):
        params = dict(options="geo_options", destination="directory")
        if name in SOURCES and name != "raster":
            params.update(source="geo_file")
        if name == "spatial":
            params.update(layer="layer", areas="layer")
        result["geo_" + name] = Operation(
            partial(run, host, name), params, ("layer",) if name in LAYERS else ()
        )
    result["geo_geotiff"] = Operation(
        partial(run, host, "raster"),
        dict(source="geo_file", options="geo_options", destination="directory"),
        (),
    )
    return result


def selector(o, level):
    query = cat.folded(o.get("query", ""))

    def match(f):
        values = {k.lower(): str(f[k]) for k in f.fields().names()}
        if o.get("parent") and values.get(f"adm{level - 1}_pcode") != o["parent"]:
            return False
        if (
            o.get("iso")
            and "adm0_a3" in values
            and o["iso"] not in [values.get(k) for k in ("adm0_a3", "iso_a3", "iso_a2")]
        ):
            return False
        if o.get("id") and o["id"] not in [
            values.get(k) for k in ("shapeid", "adm0_a3", f"adm{level}_pcode")
        ]:
            return False
        return any(
            query in cat.folded(v)
            for k, v in values.items()
            if k.startswith(
                (
                    "name",
                    "shapename",
                    "shapeiso",
                    f"adm{level}_name",
                    "admin",
                    "formal_",
                    "abbrev",
                )
            )
        )

    return match


def boundary(cache, folder, o, meta, context, check, progress):
    key = o.get("provider", "gb")
    level = o.get("level", 0)
    if type(level) != int or not 0 <= level <= 5:
        raise GeoError("Invalid level")
    if "parent" in o and (key != "hdx" or not level):
        raise GeoError("No explicit parent codes. Use spatial extraction")
    if key == "gb":
        rows, meta["catalog"] = cat.catalog(cache, check, progress)
        rows = [
            r
            for r in rows
            if r["boundaryISO"] == o.get("iso") and r["boundaryType"] == f"ADM{level}"
        ]
        if len(rows) != 1:
            raise GeoError("Unavailable or ambiguous country and ADM level")
        r = rows[0]
        url, kind = r["gjDownloadURL"], "geojson"
        meta.update(
            version=r["boundaryID"],
            published=r.get("sourceDataUpdateDate"),
            year=r.get("boundaryYearRepresented"),
            license=r["boundaryLicense"],
            attribution=meta["attribution"] + " / " + r["boundarySource"],
            coverage=r["boundaryISO"],
            term=r.get("boundaryCanonical"),
        )
    elif key == "hdx" and o.get("iso", "EGY") == "EGY" and level <= 3:
        url, kind = cat.HDX, "zip"
        o = dict(o, archive=True, member=f"egy_admin{level}.geojson")
    elif key == "ne" and level == 0:
        url, kind = cat.NE, "zip"
        o = dict(o, archive=True, member="ne_110m_admin_0_countries.shp")
    elif key == "hydro":
        url, meta["version"] = cat.specialized(key, o)
        kind = "zip"
        o = dict(o, archive=True)
    else:
        raise GeoError("Unsupported boundary source or level")
    meta.update(url=url, level=level if key != "hydro" else None)
    with (
        cache.fetch(url, kind, check, progress, version=meta["version"]) as (
            path,
            receipt,
        ),
        TemporaryDirectory() as tmp,
    ):
        meta.update(receipt=receipt, retrieved=receipt["retrieved"])
        path = select_file(path, Path(tmp), o, check)
        layer = vector(path, o, check)
        try:
            if layer.geometryType() != 2 or layer.crs().authid() != "EPSG:4326":
                raise GeoError("Unexpected boundary geometry or CRS")
            stats = save(
                layer,
                folder,
                o,
                meta,
                context,
                check,
                select=selector(o, level) if key != "hydro" else None,
            )
            if o.get("id") and stats["total"] != 1:
                raise GeoError("Unavailable or ambiguous region ID")
            if stats["total"] > 1 and o.get("query"):
                meta["warning"] = "Multiple matches. Select by source ID"
        finally:
            del layer


def osm(cache, folder, o, meta, context, check, progress):
    from qgis.core import QgsVectorLayer

    cat.filters(o)
    if "bbox" in o:
        cat.bounds(o["bbox"])
    if o.get("provider", "osm") == "osm":
        with cache.fetch(cat.INDEX, "json", check, progress) as (path, receipt):
            rows = json.loads(path.read_bytes())["features"]
            urls = [
                r["properties"]["urls"]["pbf"]
                for r in rows
                if r["properties"]["id"] == o.get("region")
            ]
        if len(urls) != 1:
            raise GeoError("Choose one Geofabrik region ID")
        meta.update(url=urls[0], catalog=receipt, coverage=o["region"])
        kind = "pbf"
    else:
        urls = list(cat.queries(o))
        kind = "osm"
    meta.update(
        receipts=[],
        outputs={},
        warning="OSM coverage is incomplete. Object counts are not institution counts. Absence is not evidence of absence.",
    )
    with TemporaryDirectory() as tmp:
        paths = []
        for i, url in enumerate(urls):
            with cache.fetch(url, kind, check, progress) as (path, receipt):
                meta["receipts"].append(receipt)
                meta["retrieved"] = receipt["retrieved"]
                if len(urls) == 1:
                    layers, duplicates = collect([path], o, check)
                else:
                    dest = Path(tmp) / f"{i}.osm"
                    with path.open("rb") as src, dest.open("xb") as out:
                        while chunk := src.read(131072):
                            check()
                            out.write(chunk)
                    paths.append(dest)
        if paths:
            layers, duplicates = collect(paths, o, check)
    meta.update(duplicates_removed=duplicates)
    if not layers:
        layers["Point"] = QgsVectorLayer(
            "Point?crs=EPSG:4326&field=osm_ref:string", "Empty", "memory"
        )
    if o.get("sites"):
        sites, excluded = representatives(layers, check)
        meta.update(
            excluded_invalid=excluded,
            derived="One point on surface per valid OSM object",
        )
        save(sites, folder, o, meta, context, check)
    for i, name in enumerate(
        sorted(layers, key=lambda n: (n != "Point", n)),
        start=int(o.get("sites", False)),
    ):
        stem = name if i else "data"
        info = {"family": name}
        save(layers[name], folder, o, info, context, check, stem)
        meta["outputs"][stem] = info
        if not i:
            meta.update(info)
    meta["total_features"] = sum(
        a["quality"]["total"] for a in meta["outputs"].values()
    )


def lineage(layer, check):
    info = dict(crs=layer.crs().authid(), features=layer.featureCount())
    if layer.providerType() == "ogr":
        source = Path(layer.source().split("|")[0])
        if source.is_file():
            info["sha256"] = filehash(source, check)
            side = source.with_name("metadata.json")
            if (
                source.name == "data.gpkg"
                and side.is_file()
                and not side.is_symlink()
                and side.stat().st_size <= 1048576
            ):
                try:
                    data = json.loads(side.read_bytes())
                except (ValueError, RecursionError):
                    return info
                if isinstance(data, dict) and data.get("sha256") == info["sha256"]:
                    info["metadata_sha256"] = filehash(side, check)
                    for k in (
                        "name",
                        "dataset",
                        "version",
                        "attribution",
                        "license",
                        "retrieved",
                        "operation",
                    ):
                        if isinstance(data.get(k), str):
                            info[k] = data[k][:512]
    return info


def run(
    host,
    action,
    destination,
    options,
    check,
    *,
    source=None,
    layer=None,
    areas=None,
    store=None,
):
    from .automation import load_layer

    cat.validate(options)
    o = options
    key = o.get(
        "provider",
        dict(boundary="gb", osm="osm", discover="gb", hydro="hydro").get(
            action, "local"
        ),
    )
    allowed = dict(
        boundary=("gb", "ne", "hdx"),
        osm=("osm", "overpass"),
        discover=("gb",),
        hydro=("hydro",),
        raster=("local", "dem", "cover", "worldpop"),
    )
    if action not in ACTIONS or key not in allowed.get(action, ("local",)):
        raise GeoError("Incompatible provider")
    if key != "local" and "source_epsg" in o:
        raise GeoError("Cannot override provider CRS")
    cache = (
        store or Cache(**o.get("cache", {}))
        if key != "local" or action == "cache"
        else None
    )
    meta = cat.PROVIDERS[key].metadata(
        operation=action, settings=o, processed=datetime.now(timezone.utc).isoformat()
    )
    if o.get("sites") and o.get("repair"):
        raise GeoError("Repair originals separately before deriving sites")
    if (
        action == "spatial"
        and o.get("operation") in ("extent", "bbox", "measure")
        and areas is None
    ):
        areas = layer
    if "source_epsg" in o and action == "spatial":
        raise GeoError("Reproject inputs before spatial processing")
    if source and key != "local":
        raise GeoError("Choose either local or remote data")
    destination = Path(destination)
    if destination.exists():
        raise FileExistsError
    context = host.context.transformContext()

    def progress(n, total):
        host.feedback.setProgressText(f"{key} · {n:,} / {total or '?'} B")
        if total and getattr(host, "atlas_progress", False):
            host.feedback.setProgress(min(95, 95 * n / total))

    check()
    with collection(destination, check) as folder:
        if action == "discover":
            meta["providers"] = {k: p.metadata() for k, p in cat.PROVIDERS.items()}
            if not o.get("registry_only"):
                rows, meta["catalog"] = cat.catalog(cache, check, progress)
                meta["countries"] = cat.discover(
                    rows, o.get("query", ""), o.get("iso", "")
                )
        elif action == "cache":
            meta.update(entries=cache.manage(check, o.get("clear")))
        elif action in ("boundary", "hydro"):
            boundary(cache, folder, o, meta, context, check, progress)
        elif action == "osm":
            osm(cache, folder, o, meta, context, check, progress)
        elif action == "spatial":
            if areas is None:
                raise GeoError("Polygon coverage required")
            meta["inputs"] = [lineage(layer, check)]
            if areas is not layer:
                meta["inputs"].append(lineage(areas, check))
            result, meta["statistics"] = spatial(host, layer, areas, o, check)
            save(result, folder, o, meta, context, check)
        elif key != "local":
            url, version = cat.specialized(key, o)
            with cache.fetch(url, "tif", check, progress, version=version) as (
                path,
                receipt,
            ):
                meta.update(
                    url=url,
                    version=version,
                    receipt=receipt,
                    retrieved=receipt["retrieved"],
                )
                raster(path, folder, meta, o, check)
        else:
            if not source:
                raise GeoError("Choose a local file")
            original = Path(source)
            if not original.is_file():
                raise GeoError("Choose a regular local file")
            meta.update(
                source_sha256=filehash(original, check), format=original.suffix.lower()
            )
            with TemporaryDirectory() as tmp:
                path = select_file(original, Path(tmp), o, check)
                if action == "raster":
                    if path.suffix.lower() not in (".tif", ".tiff"):
                        raise GeoError("Choose a GeoTIFF")
                    raster(path, folder, meta, o, check)
                else:
                    data = vector(path, o, check)
                    try:
                        if action == "quality":
                            meta.update(
                                quality=quality(data, check, o.get("required", [])),
                                original_crs=data.crs().authid()
                                or data.crs().toWkt()
                                or None,
                            )
                        else:
                            save(data, folder, o, meta, context, check)
                    finally:
                        del data
        check()
        if action == "quality":
            meta["crs"] = meta["original_crs"]
        if "receipt" in meta or meta.get("receipts"):
            receipt = meta.get("receipt") or meta["receipts"][0]
            if not meta["published"]:
                meta["last_modified"] = receipt.get("modified")
            if not meta["version"]:
                meta["version"] = receipt["sha256"]
            meta["cache_age_days"] = round(
                (datetime.now(timezone.utc).timestamp() - receipt["created"]) / 86400, 3
            )
        (folder / "metadata.json").write_text(
            json.dumps(meta, ensure_ascii=False, allow_nan=False, indent=2),
            encoding="utf8",
        )
    if action in LAYERS:
        return load_layer(destination / "data.gpkg", "result", check)
    return {}, {
        "features": meta.get("quality", {}).get("total", 0) if action != "raster" else 0
    }
