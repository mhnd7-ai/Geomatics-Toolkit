"""WGS84 boundary evidence and per-profile decisions. Never rewrite source codes."""

import hashlib
import math
from qgis.core import (
    QgsCoordinateReferenceSystem, QgsCoordinateTransformContext, QgsDistanceArea,
    QgsGeometry, QgsPointXY, QgsRectangle,
)
from .globe import key
from .geo_store import GeoError


def split_seam(g):
    """Split short geographic edges crossing 180°. Leave already split islands alone."""
    if g.boundingBox().width() <= 180 or g.type() != 2:
        return g
    parts = []
    changed = False
    for polygon in g.asMultiPolygon() if g.isMultipart() else [g.asPolygon()]:
        if not any(abs(a.x()-b.x()) > 180 for ring in polygon for a, b in zip(ring, ring[1:])):
            parts.append(polygon)
            continue
        changed = True
        shifted = QgsGeometry.fromPolygonXY([
            [QgsPointXY(p.x() + (360 if p.x() < 0 else 0), p.y()) for p in ring]
            for ring in polygon
        ])
        if shifted.boundingBox().width() >= 180 or not shifted.isGeosValid():
            raise GeoError("Ambiguous date-line polygon. Supply split boundaries.")
        for west in (0, 180):
            half = shifted.intersection(QgsGeometry.fromRect(QgsRectangle(west, -90, west+180, 90)))
            if half.lastError() or half.isEmpty() or half.type() != 2:
                raise GeoError("Cannot split date-line polygon")
            if west and int(half.translate(-360, 0)):
                raise GeoError("Cannot shift polygon")
            parts.extend(half.asMultiPolygon() if half.isMultipart() else [half.asPolygon()])
    if not changed:
        return g
    result = QgsGeometry.fromMultiPolygonXY(parts)
    if not result.isGeosValid():
        raise GeoError("Invalid split polygon")
    return result


def meter():
    d = QgsDistanceArea()
    d.setSourceCrs(QgsCoordinateReferenceSystem("EPSG:4326"), QgsCoordinateTransformContext())
    if not d.setEllipsoid("WGS84"):
        raise GeoError("WGS84 ellipsoid unavailable")
    return d


def area(d, g):
    value = abs(d.measureArea(g)) / 1e6
    if not math.isfinite(value) or value <= 0:
        raise GeoError("Invalid surface area")
    return value


def metrics(d, g, h, minimum, tolerance):
    overlap = g.intersection(h)
    if overlap.lastError():
        raise GeoError("Cannot evaluate overlap")
    if overlap.isEmpty() or overlap.type() != 2:
        return None
    a, b, shared = area(d, g), area(d, h), area(d, overlap)
    x, y = min(1., shared/a), min(1., shared/b)
    delta = abs(b-a)
    return a, b, x, y, delta, min(x, y)*100 >= minimum and delta <= tolerance


def stamp(row):
    return hashlib.sha256(row["wkb"]).hexdigest()


def decision(child, parent, status, evidence):
    if (status not in ("accept", "reject") or not isinstance(evidence, str)
            or not 1 <= len(evidence.strip()) <= 300
            or child["iso"] != parent["iso"]
            or child.get("parent") != parent["id"]
            or child.get("_parent_key") != key(parent)
            or child.get("_parent_hash") != stamp(parent)
            or int(child["level"]) != int(parent["level"]) + 1
            or child["invalid"] or parent["invalid"]
            or not 0 < (child.get("share") or 0) <= 1):
        raise GeoError("Invalid parent, overlap or evidence / راجع التبعية والتداخل والمرجع")
    return dict(child=list(key(child)), parent=list(key(parent)),
                child_hash=stamp(child), parent_hash=stamp(parent),
                status=status, evidence=evidence.strip())


def apply_review(child, parent, records):
    if not parent:
        return child
    item = dict(child)
    item.pop("parent_review", None)
    item["candidate"] = item["_source_candidate"]
    saved = records.get(str(key(item)))
    if isinstance(saved, dict):
        try:
            expected = decision(item, parent, saved.get("status"), saved.get("evidence"))
        except (GeoError, TypeError, ValueError):
            return item
        if saved == expected:
            item["parent_review"] = expected
            item["candidate"] = expected["status"] != "accept"
    return item


def current_links(rows, records, parents):
    """Resolve against this profile. A serialized approval is never authoritative."""
    from .globe import review

    result = []
    for source in rows:
        item = dict(source)
        old = item.pop("parent_review", None)
        ref = tuple(item.get("_parent_key") or ())
        if ref:
            item["_parent_key"] = ref
        if ref or old:
            item["candidate"] = item.get("_source_candidate", True)
        saved = records.get(str(key(item)))
        if saved and saved.get("child") == list(key(item)):
            same_child = saved.get("child_hash") == stamp(item)
            same_parent = list(ref) == saved.get("parent")
            if same_child and saved.get("status") == "reject" and (not ref or same_parent):
                raise GeoError("Rejected local parent link / علاقة إدارية مرفوضة")
            if same_parent:
                parent = parents.get(ref)
                if not parent or not same_child or stamp(parent) != item.get("_parent_hash"):
                    raise GeoError("Reload parent and review link / أعد تحميل المنطقة الأصل ومراجعة التبعية")
                item = apply_review(item, parent, records)
                if not item.get("parent_review"):
                    raise GeoError("Review changed parent link")
        result.append(item)
    review(result)
    return result
