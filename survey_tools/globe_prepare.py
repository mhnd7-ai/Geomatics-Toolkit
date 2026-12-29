"""Prepare separate, atomic atlas inputs using worker-owned layers."""

from pathlib import Path
import json
import shutil
from qgis.core import (
    QgsProcessingFeedback,
    QgsProcessingContext,
    QgsFeature,
    QgsField,
    QgsFields,
    QgsVectorLayer,
    QgsGeometry,
    QgsFeatureRequest,
    QgsSpatialIndex,
    QgsWkbTypes,
    QgsRectangle,
)
from .globe import review, REFERENCE, key
from .globe_data import geom, archive
from .geo_engine import run
from .geo_catalog import PROVIDERS, PLACES
from .geo_store import GeoError
from .geo_import import vector, save, crs
from .geo_reference import conversion
from .automation import Host
from .geo_credits import manifest
from .pages import collection


def write(path, data):
    with path.open("x", encoding="utf8") as stream:
        json.dump(data, stream, ensure_ascii=False, allow_nan=False, indent=2)


def envelope(rows):
    box = QgsRectangle()
    box.setNull()
    for row in rows:
        box.combineExtentWith(geom(row).boundingBox())
    return [box.xMinimum(), box.yMinimum(), box.xMaximum(), box.yMaximum()]


def coverage(rows, dissolve, check):
    review(rows)
    layer = QgsVectorLayer(
        "MultiPolygon?crs=EPSG:4326&field=code:string(0)&field=label:string(0)&field=country:string&field=adm:string&field=provider:string&field=edition:string&field=population:double",
        "Coverage",
        "memory",
    )
    index = QgsSpatialIndex(flags=QgsSpatialIndex.FlagStoreFeatureGeometries)

    def add(g, attrs):
        if not g.convertToMultiType():
            raise GeoError("Polygon promotion failed")
        f = QgsFeature(layer.fields())
        f.setGeometry(g)
        f.setAttributes(attrs + [None])
        if not layer.dataProvider().addFeature(f):
            raise GeoError("Cannot write region")

    if not rows:
        raise GeoError("Choose a region / اختار منطقة")
    parts = []
    for i, r in enumerate(rows):
        check()
        g = geom(r)
        if r["invalid"] or g.isEmpty() or not g.isGeosValid():
            raise GeoError("Invalid coverage / حدود غير صالحة")
        if not dissolve:
            for j in index.intersects(g.boundingBox()):
                other = index.geometry(j)
                if g.intersects(other) and not g.touches(other):
                    raise GeoError(
                        "Overlapping regions. Dissolve or remove overlaps / تداخل في الحدود"
                    )
            f = QgsFeature(i)
            f.setGeometry(g)
            if not index.addFeature(f):
                raise GeoError("Index failed")
            add(
                g, [r[k] for k in ("id", "name", "iso", "level", "provider", "version")]
            )
        parts.append(g)
    while len(parts) > 1:
        merged = []
        for start in range(0, len(parts), 64):
            check()
            batch = parts[start:start + 64]
            result = QgsGeometry.unaryUnion(batch) if len(batch) > 1 else batch[0]
            if result.isEmpty() or result.lastError():
                raise GeoError("Invalid partial union")
            merged.append(result)
        parts = merged
    union = parts[0]
    if union.isEmpty() or not union.isGeosValid():
        raise GeoError("Invalid union")
    if dissolve:
        add(union, ["union", "Combined / مجمع", "", "", "derived", ""])
    return layer, union


PARTIAL_FIELD = "atlas_partial"


def clip(source, zone, o, ctx, check):
    """Coarse spatial prefilter, exact intersection, retain original columns."""
    if not source.crs().isValid():
        raise GeoError("Missing CRS")
    if o["geometry"] and int(source.geometryType()) != o["geometry"] - 1:
        raise GeoError("Unexpected geometry type")
    mask = QgsGeometry(zone)
    if source.crs() != crs(4326):
        if int(mask.transform(conversion(crs(4326), source.crs(), ctx, {}))):
            raise GeoError("Cannot project study area")
    wkb = (
        source.wkbType()
        if source.geometryType() == 0
        else QgsWkbTypes.multiType(source.wkbType())
    )
    engine = QgsGeometry.createGeometryEngine(mask.constGet())
    engine.prepareGeometry()
    from .globe_rules import predicate
    from qgis.core import QgsVariantUtils

    rule = predicate(o["conditions"]) if o.get("conditions") else None
    names = source.fields().names()
    polygon = int(source.geometryType()) == 2
    previous = source.fields().lookupField(PARTIAL_FIELD) if polygon else -1
    if previous >= 0 and (names[previous] != PARTIAL_FIELD or not source.fields().at(previous).isNumeric()):
        raise GeoError("Reserved field / حقل محجوز: " + PARTIAL_FIELD)
    field = o.get("field")
    if field and field not in source.fields().names():
        raise GeoError("Check attribute field")

    def features(stream):
        stream.excluded = 0
        for f in source.getFeatures(
            QgsFeatureRequest().setFilterRect(mask.boundingBox())
        ):
            check()
            if field and str(f[field]) != o.get("value"):
                continue
            if rule and not rule(
                {
                    k: None
                    if QgsVariantUtils.isNull(v)
                    else v.toString("yyyy-MM-dd")
                    if hasattr(v, "toString")
                    else v
                    for k, v in zip(names, f.attributes())
                }
            ):
                continue
            g = f.geometry()
            if g.isEmpty() or not g.isGeosValid():
                stream.excluded += 1
                continue
            if not engine.intersects(g.constGet()):
                continue
            partial = False
            if polygon and previous >= 0:
                prior = f[previous]
                if QgsVariantUtils.isNull(prior) or prior not in (0, 1):
                    raise GeoError("Invalid clipping history / سجل القص غير صالح")
                partial = bool(prior)
            if not engine.contains(g.constGet()):
                g = g.intersection(mask)
                if g.lastError():
                    raise GeoError("Failed intersection")
                if g.isEmpty() or g.type() != source.geometryType():
                    continue
                # Topological equality ignores coordinate order and shared edges.
                if polygon and not g.isGeosEqual(f.geometry()):
                    partial = True
            if polygon:
                if previous < 0:
                    attrs = f.attributes()
                    f.setFields(stream.fields())
                    f.setAttributes(attrs + [int(partial)])
                else:
                    f.setAttribute(previous, int(partial))
            if QgsWkbTypes.isMultiType(wkb):
                g.convertToMultiType()
            f.setGeometry(g)
            yield f

    stream = _Stream(source, wkb, features)
    if polygon and previous < 0:
        from qgis.PyQt.QtCore import QMetaType
        output_fields = QgsFields(source.fields())
        if not output_fields.append(QgsField(PARTIAL_FIELD, QMetaType.Type.Int)):
            raise GeoError("Cannot track polygon clipping")
        stream.fields = lambda: output_fields
    return stream


class _Stream:
    """Single-pass adapter. Avoid a local class keeping a worker's OGR layer alive."""

    def __init__(self, source, wkb, features):
        self.fields = source.fields
        self.crs = source.crs
        self.geometryType = source.geometryType
        self.excluded = 0
        self._wkb = wkb
        self._features = features

    def featureCount(self):
        return -1

    def wkbType(self):
        return self._wkb

    def getFeatures(self):
        return self._features(self)


def prepare(cache, check, progress, rows, o, root):
    from .atlas import atlas

    class Feedback(QgsProcessingFeedback):
        def setProgressText(self, value):
            progress(value, None)

        def pushWarning(self, value):
            progress(value, None)

    host = Host(QgsProcessingContext(), Feedback())
    ctx = host.context.transformContext()
    opts = dict(profile=o["profile"], chunk=o["chunk"], memory_mb=o["memory_mb"])
    outputs = []

    def stage(name, source, records, extra):
        check()
        meta = dict(
            operation=name, regions=[key(r) for r in rows], **extra, **manifest(records)
        )
        with collection(root / name, check) as dest:
            save(source, dest, dict(opts, target_epsg=o["epsg"]), meta, ctx, check)
            if hasattr(source, "excluded"):
                extra["excluded"] = meta["excluded"] = source.excluded
            if isinstance(source, _Stream) and int(source.geometryType()) == 2:
                meta["clip_status_field"] = PARTIAL_FIELD
            for warning in meta["warnings"]:
                progress(warning, None)
            write(dest / "metadata.json", meta)
        outputs.append(
            dict(
                name=name,
                fallback=records[-1].get("fallback", {}).get("selected"),
                count=meta["quality"]["written"],
                invalid=meta["quality"]["invalid"],
                excluded=meta.get("excluded", 0),
                sha256=meta["sha256"],
            )
        )
        return vector(root / name / "data.gpkg", {}, check)

    def notify(title, p):
        check()
        progress(title, p)

    if root.exists():
        raise GeoError("Choose an unused output folder")
    if shutil.disk_usage(root.parent).free < 1024**2:
        raise GeoError("Insufficient disk space")
    notify("Coverage / التغطية", 3)
    layer, zone = coverage(rows, o["dissolve"], check)
    refs = []
    for r in rows:
        refs.append(
            PROVIDERS.get(r["provider"], PROVIDERS["local"]).metadata(
                version=r["version"],
                coverage=r["iso"],
                url=r.get("url"),
                license=r.get("license"),
                attribution=r.get("attribution"),
                retrieved=r.get("retrieved"),
            )
            if r.get("license")
            else PROVIDERS.get(r["provider"], PROVIDERS["local"]).metadata(
                version=r["version"], coverage=r["iso"], url=r.get("url")
            )
        )
        if r.get("stale"):
            refs[-1].update(freshness="stale", retrieved=r.get("retrieved"))
    root.mkdir()
    write(
        root / "selection.json",
        dict(
            regions=[
                {k: v for k, v in r.items() if k != "wkb" and not k.startswith("_")}
                for r in rows
            ],
            extent=envelope(rows),
            dissolved=o["dissolve"],
        ),
    )
    polygons = stage("coverage", layer, refs, {})
    source = o["source"]
    points = None

    def process(name, src, metadata):
        nonlocal points
        clipped = clip(src, zone, o, ctx, check)
        saved = stage(
            name,
            clipped,
            [*refs, metadata],
            dict(
                excluded=0,
                fields=typed_fields(src),
                filter_field=o.get("field"),
                compound=bool(o.get("conditions")),
            ),
        )
        if saved.geometryType() == 0:
            if points is None or not points.featureCount():
                points = saved
        if o["duplicates"]:
            fields = {k.lower(): k for k in saved.fields().names()}
            mapping = {
                k: fields[k]
                for k in ("name", "category", "phone", "address")
                if k in fields
            }
            if not mapping:
                raise GeoError("Duplicate review requires named attributes")
            run(
                host,
                "match",
                root / (name + "-review"),
                dict(mapping=[mapping] * 2),
                check,
                layer=saved,
                areas=saved,
            )

    cats = o["categories"]
    if source in ("reference", "places"):
        files = (
            {k: REFERENCE[k] for k in cats}
            if source == "reference"
            else {"places": PLACES}
        )
        if not files:
            raise GeoError("Select feature types")
        for i, (name, url) in enumerate(files.items()):
            notify(name, 10 + i * 65 / len(files))
            with archive(cache, url, check, progress) as (src, receipt):
                try:
                    process(
                        name,
                        src,
                        PROVIDERS["ne"].metadata(
                            dataset=name,
                            stale=receipt.get("stale",False),
                            version=receipt["sha256"],
                            retrieved=receipt["retrieved"],
                            url=url,
                        ),
                    )
                finally:
                    del src
    elif source in ("osm", "overpass", "local_osm", "local", "hydro"):
        notify(source, 15)
        action = {"local": "import", "local_osm": "local_osm", "hydro": "hydro"}.get(
            source, "osm"
        )
        args = {}
        if action in ("import", "local_osm"):
            args["source"] = Path(o["input"])
        if action in ("local_osm", "osm"):
            opts.update(
                categories=cats,
                bbox=envelope(rows),
                sites=o["geometry"] == 1 or o["atlas"],
            )
            if action == "osm":
                if source == "overpass":
                    from .globe_rules import remote_categories
                    args["query_categories"] = remote_categories(cats, o.get("conditions"))
                opts["provider"] = source
                if o.get("region"):
                    opts["region"] = o["region"]
                if o["fallback"] != "none":
                    opts["fallback"] = o["fallback"]
        if source == "hydro":
            opts.update(
                region=o["region"], member=o["member"], accepted_license=o["accept"]
            )
        result = run(host, action, root / "original", opts, check, store=cache, **args)[
            0
        ]["layer"]
        info = json.loads((root / "original/metadata.json").read_bytes())
        if info.get("outputs") and not opts.get("sites"):
            for family in info["outputs"]:
                if (root / "original" / (family + ".gpkg")).is_file():
                    src = vector(root / "original" / (family + ".gpkg"), {}, check)
                    if (
                        not o["geometry"]
                        or int(src.geometryType()) + 1 == o["geometry"]
                    ):
                        process(family, src, info)
            if len(outputs) == 1:
                process("features", result, info)
        else:
            process("features", result, info)
    elif source != "coverage":
        notify(source, 12)
        args = {}
        if source in ("climate", "hydrosheds"):
            args["source"] = Path(o["input"])
            opts.update(
                product="category" if source == "hydrosheds" else "climate",
                units=o["units"],
                variable=o["variable"],
                period=o["period"],
            )
        else:
            opts.update(provider=source, bbox=envelope(rows))
            if source == "worldpop":
                if len(set(r["iso"] for r in rows)) != 1:
                    raise GeoError("Choose one country")
                opts.update(iso=rows[0]["iso"], year=o["year"])
        run(host, "raster", root / "raster", opts, check, store=cache, **args)
        outputs.append(
            dict(
                name="raster",
                quality=json.loads((root / "raster/metadata.json").read_bytes())[
                    "quality"
                ],
            )
        )
    if o["atlas"]:
        if points is None or not points.featureCount():
            raise GeoError("Atlas needs point results / الأطلس يحتاج نقاط")
        notify("Atlas / الأطلس", 85)
        atlas(
            polygons,
            points,
            "label",
            "population",
            root / "atlas",
            dict(dpi=96, individual=False, png=False),
            check,
        )
    check()
    with collection(root / "complete", check) as dest:
        write(dest / "summary.json", outputs)
        # Portable Workflow Builder / batch recheck. Paths are supplied at runtime.
        write(
            dest / "quality-batch.json",
            dict(
                version=1,
                steps=[
                    dict(
                        id="review",
                        operation="geo_quality",
                        params=dict(
                            source="$input",
                            destination="quality",
                            options=dict(
                                profile=o["profile"],
                                memory_mb=o["memory_mb"],
                                chunk=o["chunk"],
                            ),
                        ),
                    )
                ],
            ),
        )
    return outputs


def execute_groups(cache, check, progress, rows, o, root, resume=False):
    """Independent group receipts. Do not sum across potentially overlapping areas."""
    from .globe_rules import partitions

    mode = o.get("partition", 0)
    if not mode:
        if resume:
            raise GeoError("Resume requires grouped output")
        return prepare(cache, check, progress, rows, o, root)
    if mode == 4 and (
        o["source"] not in ("reference", "local_osm") or not o["categories"]
    ):
        raise GeoError(
            "Select Natural Earth categories or local OSM / اختار فئات مرجعية أو OSM محلي"
        )
    groups = partitions(rows, mode, o["categories"])
    from .recovery import acquire
    from .geo_resume import atomic
    from .globe_session import signature

    review(rows)
    token = signature(rows, o, check)
    state = root / "atlas-checkpoint.json"
    if resume:
        if root.is_symlink() or state.is_symlink() or not state.is_file():
            raise GeoError("Missing checkpoint")
    else:
        root.mkdir()
    with acquire(root):
        if resume:
            if state.stat().st_size > 16777216 or (root / "run").exists():
                raise GeoError("Use Retry failed groups for a finished run")
            journal = json.loads(state.read_bytes())
            if journal["signature"] != token:
                raise GeoError("Restore the original inputs and settings")
        else:
            journal = dict(signature=token, done={})
            atomic(state, journal)
        return run_groups(cache, check, progress, o, root, groups, mode, state, journal)


def run_groups(cache, check, progress, o, root, groups, mode, state, journal):
    from .geo_resume import atomic
    from .globe_session import inventory, reuse
    from uuid import uuid4

    results = []
    failed = []
    for i, (name, items) in enumerate(groups.items()):
        check()

        def update(text, n):
            if isinstance(text, int):
                progress(text, n)
            else:
                progress(
                    name + " · " + text,
                    (100 * i + n) / len(groups) if n is not None else None,
                )

        previous = journal["done"].get(name)
        if previous:
            actual = previous["folder"]
            import re
            if not re.fullmatch(re.escape(name) + r"(?:-[0-9a-f]{32})?", actual):
                raise GeoError("Invalid checkpoint group")
            parts = reuse(root / actual, previous["digest"], check)
            results.extend(dict(part, group=actual, regions=[key(r) for r in items]) for part in parts)
            continue
        actual = name if not (root / name).exists() else name + "-" + uuid4().hex
        try:
            options = (
                dict(o, categories=[name.removeprefix("category-")]) if mode == 4 else o
            )
            parts = prepare(cache, check, update, items, options, root / actual)
        except InterruptedError:
            raise
        except (ValueError, OSError, RuntimeError) as exc:
            failed.append(
                dict(
                    group=name,
                    reason=type(exc).__name__,
                    regions=[key(r) for r in items],
                )
            )
            marker = root / (actual + ".failed.json")
            if marker.exists():
                marker = root / (actual + "-" + uuid4().hex + ".failed.json")
            write(marker, failed[-1])
            continue
        journal["done"][name] = dict(folder=actual, digest=inventory(root / actual, check))
        atomic(state, journal)
        for part in parts:
            results.append(dict(part, group=actual, regions=[key(r) for r in items]))
    check()
    with collection(root / "run", check) as dest:
        write(
            dest / "groups.json",
            dict(results=results, failed=failed, source=o["source"], partition=mode),
        )
    if failed:
        raise GeoError(f"{len(failed)} groups failed / مجموعات فشلت · run/groups.json")
    return results


def typed_fields(layer):
    return {f.name(): f.typeName() or str(f.type()) for f in layer.fields()}


def discover_fields(cache, o, check, progress):
    """Inspect local files and cached archives without triggering a download."""
    from copy import copy
    from .geo_engine import boundary
    from .geo_store import CacheMiss

    src = o["source"]
    if src in ("overpass", "osm", "local_osm"):
        names = ["osm_ref", "category", "name"]
        if not (o["geometry"] == 1 or o["atlas"]):
            names.append("tags")
        return {k: "String" for k in names}
    if src == "local":
        return typed_fields(vector(Path(o["input"]), {}, check))
    cache = copy(cache)
    cache.offline = True
    cache.refresh = False
    if src == "hydro":
        opts = dict(provider=src, region=o["region"], member=o["member"], accepted_license=o["accept"])
        return boundary(cache, None, opts, {}, None, check, progress,
                        consume=lambda path: typed_fields(vector(path, opts, check)))
    fields = {}
    urls = [PLACES] if src == "places" else (
        [REFERENCE[k] for k in o["categories"]] if src == "reference" else []
    )
    for url in urls:
        try:
            with archive(cache, url, check, progress) as (layer, _):
                for name, kind in typed_fields(layer).items():
                    fields.setdefault(name, set()).add(kind)
                del layer
        except CacheMiss:
            continue
    return {k: " / ".join(sorted(v)) for k, v in fields.items()}
