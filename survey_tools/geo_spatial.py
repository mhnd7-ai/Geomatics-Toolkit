"""Predicates and statistics for worker-owned layers. Planar predicates, ellipsoid measures."""

from collections import Counter
from qgis.core import (
    QgsFeature,
    QgsField,
    QgsSpatialIndex,
    QgsGeometry,
    QgsRectangle,
    QgsMemoryProviderUtils,
    QgsWkbTypes,
)
from qgis.PyQt.QtCore import QMetaType
from .geo_store import GeoError
from .geo_import import distance


def wrapped(g):
    """Split short arcs at ±180 in EPSG:4326. Never silently flatten Z or M."""
    if g.boundingBox().width() <= 180:
        return g
    if QgsWkbTypes.hasZ(g.wkbType()) or QgsWkbTypes.hasM(g.wkbType()):
        raise GeoError("Split dimensional geometry explicitly")
    pieces = []
    for part in g.asGeometryCollection() if g.isMultipart() else [g]:
        if part.boundingBox().width() <= 180:
            pieces.append(part)
            continue
        shape = QgsGeometry(part)
        for index, p in enumerate(part.vertices()):
            if p.x() < 0 and not shape.moveVertex(p.x() + 360, p.y(), index):
                raise GeoError("Cannot unwrap vertex")
        if shape.boundingBox().width() > 180:
            raise GeoError("Ambiguous longitude span")
        for x in [0, 180]:
            piece = shape.intersection(
                QgsGeometry.fromRect(QgsRectangle(x, -90, x + 180, 90))
            )
            if piece.lastError():
                raise GeoError("Date line split failed")
            if not piece.isEmpty() and piece.type() == g.type():
                if x:
                    piece.translate(-360, 0)
                pieces.extend(
                    piece.asGeometryCollection() if piece.isMultipart() else [piece]
                )
    output = QgsGeometry.collectGeometry(pieces)
    if output.isEmpty() or not output.isGeosValid():
        raise GeoError("Invalid split geometry")
    return output


def boxes(extent):
    from .geo_catalog import bounds

    w, s, e, n = bounds(extent)
    return [
        QgsGeometry.fromRect(QgsRectangle(x, s, y, n))
        for x, y in ([(w, e)] if w < e else [(w, 180), (-180, e)])
        if x < y
    ]


def usable(g):
    if g.isEmpty() or not g.isGeosValid():
        raise GeoError("Validate or repair geometry before processing")
    return g


def spatial(host, layer, areas, options, check):
    mode = options.get("operation", "clip")
    pred = options.get("predicate", "intersects" if mode != "count" else "contains")
    if not layer.crs().isValid() or (
        mode not in ("extent", "measure", "bbox")
        and (layer.crs() != areas.crs() or areas.geometryType() != 2)
    ):
        raise GeoError("Expected polygon areas in the same known CRS")
    if mode == "extent":
        if layer.crs().authid() != "EPSG:4326":
            raise GeoError("Extent filter requires EPSG:4326")
        areas = QgsMemoryProviderUtils.createMemoryLayer(
            "bbox", areas.fields(), QgsWkbTypes.Polygon, layer.crs()
        )
        for shape in boxes(options.get("bbox")):
            item = QgsFeature(areas.fields())
            item.setGeometry(shape)
            if not areas.dataProvider().addFeature(item):
                raise GeoError("Cannot create extent")
        mode = "extract"
    if mode in ("clip", "intersection"):
        for source in [layer, areas]:
            for f in source.getFeatures():
                check()
                usable(f.geometry())
        params = {"INPUT": layer, "OVERLAY": areas, "OUTPUT": "memory:"}
        if mode == "intersection":
            params["OVERLAY_FIELDS_PREFIX"] = "region_"
        result = host.native("native:" + mode, params)["OUTPUT"]
        if result is None:
            raise GeoError("Overlay failed")
        return result, dict(features=result.featureCount())
    if mode not in ("join", "extract", "count", "measure", "bbox"):
        raise GeoError("Unsupported operation")
    if pred not in ("intersects", "contains", "touches", "overlaps", "within"):
        raise GeoError("Invalid predicate")
    index = QgsSpatialIndex(QgsSpatialIndex.FlagStoreFeatureGeometries)
    regions = {}
    for zone in () if mode in ("measure", "bbox") else areas.getFeatures():
        check()
        usable(zone.geometry())
        if not index.addFeature(zone):
            raise GeoError("Spatial index failed")
        regions[zone.id()] = zone
    if not regions and mode not in ("measure", "bbox"):
        raise GeoError("Empty coverage")
    base = areas if mode == "count" else layer
    fields = base.fields()

    def field(name, kind):
        if fields.lookupField(name) >= 0 or not fields.append(QgsField(name, kind)):
            raise GeoError("Output field conflict")

    if mode == "count":
        field("service_count", QMetaType.Type.LongLong)
        field("ambiguous", QMetaType.Type.LongLong)
    if mode == "join":
        field("match_count", QMetaType.Type.Int)
        for item in areas.fields():
            col = QgsField(item)
            col.setName("region_" + item.name())
            if fields.lookupField(col.name()) >= 0 or not fields.append(col):
                raise GeoError("Join field conflict")
    if mode == "measure":
        measure = distance(layer.crs(), host.context.transformContext())
        field("area_m2", QMetaType.Type.Double)
        field("length_m", QMetaType.Type.Double)
    output = QgsMemoryProviderUtils.createMemoryLayer(
        mode,
        fields,
        QgsWkbTypes.Polygon if mode == "bbox" else base.wkbType(),
        base.crs(),
    )
    provider = output.dataProvider()
    counts = Counter()
    ambiguous = Counter()
    stats = Counter(input=0, assigned=0, ambiguous=0, outside=0)
    pending = []

    def emit(f, g, extra):
        item = QgsFeature(fields)
        item.setAttributes(f.attributes() + extra)
        item.setGeometry(g)
        pending.append(item)
        if len(pending) >= 512:
            if not provider.addFeatures(pending)[0]:
                raise GeoError("Spatial write failed")
            pending.clear()

    for f in layer.getFeatures():
        check()
        g = usable(f.geometry())
        stats["input"] += 1
        if mode == "measure":
            if g.type() == 0:
                raise GeoError("Expected lines or polygons")
            polygon = g.type() == 2
            emit(
                f,
                g,
                [
                    measure.measureArea(g) if polygon else None,
                    measure.measurePerimeter(g)
                    if polygon
                    else measure.measureLength(g),
                ],
            )
            continue
        if mode == "bbox":
            if g.boundingBox().isEmpty():
                raise GeoError("Degenerate envelope")
            emit(f, QgsGeometry.fromRect(g.boundingBox()), [])
            continue
        matches = []
        touches = []
        for key in sorted(index.intersects(g.boundingBox())):
            check()
            area = index.geometry(key)
            if area.touches(g):
                touches.append(key)
            if g.within(area) if pred == "within" else getattr(area, pred)(g):
                matches.append(key)
        uncertain = len(matches) > 1 or bool(touches and pred != "touches")
        if uncertain:
            stats["ambiguous"] += 1
            ambiguous.update(set(matches + touches))
        elif matches:
            counts[matches[0]] += 1
            stats["assigned"] += 1
        else:
            stats["outside"] += 1
        if mode == "extract" and matches:
            emit(f, g, [])
        if mode == "join":
            extra = (
                regions[matches[0]].attributes()
                if matches and not uncertain
                else [None] * len(areas.fields())
            )
            emit(f, g, [len(matches)] + extra)
    if mode == "count":
        for k, f in regions.items():
            check()
            emit(f, f.geometry(), [counts[k], ambiguous[k]])
    if pending and not provider.addFeatures(pending)[0]:
        raise GeoError("Spatial write failed")
    output.updateExtents()
    return output, dict(stats, features=output.featureCount())
