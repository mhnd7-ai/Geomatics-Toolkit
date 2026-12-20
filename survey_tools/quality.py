"""Inspect worker-owned layers. Nearness is a warning, never a merge rule."""

import math
from collections import Counter
from decimal import Decimal, InvalidOperation
from qgis.core import (
    QgsFeature,
    QgsGeometry,
    QgsSpatialIndex,
    QgsVariantUtils,
    QgsWkbTypes,
    QgsMemoryProviderUtils,
)
from .reports import document
from .rules import policy


def review(host, layer, destination, options, check):
    o = policy(options)
    mode = o.get("mode", "preview")
    advanced = mode == "advanced"
    applying = mode != "preview"
    fields = layer.fields()
    names = fields.names()
    key = o.get("id") or next(
        (k for k in ("point_number", "id", "fid") if k in names), None
    )
    required = set(o.get("required", []))
    numeric = set(o.get("numeric", []))
    tables = o.get("replacements", {})
    configured = required | numeric | set(tables) | ({key} if key else set())
    if configured - set(names):
        raise ValueError("Missing configured field")
    cleaned = (
        QgsMemoryProviderUtils.createMemoryLayer(
            "clean", fields, layer.wkbType(), layer.crs()
        )
        if applying
        else layer
    )
    stats = Counter(input=0, proposed=0, applied=0)
    ids = set()
    positions = set()
    tolerance = o.get("near", 0)
    spatial = (
        QgsSpatialIndex(QgsSpatialIndex.FlagStoreFeatureGeometries)
        if tolerance
        else None
    )

    def rows():
        pending = []
        for f in layer.getFeatures():
            check()
            stats["input"] += 1
            fid = f.id()
            g = f.geometry()
            changes = {}

            def issue(
                code,
                field="",
                old="",
                new="",
                reason="Review",
                severity="Warning",
                correct=False,
            ):
                stats[severity] += 1
                if correct:
                    stats["proposed"] += 1
                    if applying:
                        stats["applied"] += 1
                return (fid, severity, code, field, str(old), str(new), reason)

            if g.isEmpty():
                yield issue("empty_geometry", severity="Critical")
            else:
                if not g.isGeosValid():
                    fixed = (
                        g.makeValid()
                        if o.get("repair")
                        and (advanced or not applying)
                        and not QgsWkbTypes.hasZ(g.wkbType())
                        and not QgsWkbTypes.hasM(g.wkbType())
                        else None
                    )
                    if (
                        fixed
                        and fixed.wkbType() == g.wkbType()
                        and not fixed.isEmpty()
                        and fixed.isGeosValid()
                    ):
                        yield issue(
                            "invalid_geometry",
                            "geometry",
                            g.asWkt(),
                            fixed.asWkt(),
                            "GEOS makeValid",
                            correct=True,
                        )
                        if advanced:
                            g = fixed
                    else:
                        yield issue(
                            "invalid_geometry",
                            reason=g.lastError() or "GEOS validity",
                            severity="Critical",
                        )
                vertices = list(g.vertices())
                if any(
                    not math.isfinite(p.x())
                    or not math.isfinite(p.y())
                    or (
                        layer.crs().isGeographic()
                        and (abs(p.x()) > 180 or abs(p.y()) > 90)
                    )
                    for p in vertices
                ):
                    yield issue("coordinate_bounds", severity="Critical")
                else:
                    location = (
                        (vertices[0].x(), vertices[0].y())
                        if len(vertices) == 1
                        else bytes(g.asWkb())
                    )
                    if location in positions:
                        yield issue("duplicate_geometry", severity="Error")
                    positions.add(location)
                    if spatial is not None:
                        for other in spatial.intersects(
                            g.boundingBox().buffered(tolerance)
                        ):
                            check()
                            distance = g.distance(spatial.geometry(other))
                            if 0 < distance <= tolerance:
                                yield issue(
                                    "near",
                                    "geometry",
                                    other,
                                    reason="XY in layer units",
                                )
                        spatial.addFeature(f)
                    if "precision" in o and (advanced or not applying):
                        fixed = QgsGeometry(g)
                        for i, p in enumerate(vertices):
                            p.setX(round(p.x(), o["precision"]))
                            p.setY(round(p.y(), o["precision"]))
                            if not fixed.moveVertex(p, i):
                                raise ValueError("Cannot round vertex")
                        if not fixed.equals(g):
                            valid = fixed.isGeosValid() and not fixed.isEmpty()
                            yield issue(
                                "precision",
                                "geometry",
                                g.asWkt(),
                                fixed.asWkt(),
                                "Round XY" if valid else "Unsafe rounding",
                                correct=valid,
                            )
                            if advanced and valid:
                                g = fixed
            for i, name in enumerate(names):
                v = f[i]
                if QgsVariantUtils.isNull(v) or isinstance(v, str) and not v.strip():
                    yield issue(
                        "missing",
                        name,
                        severity="Error"
                        if name in required or name == key
                        else "Warning",
                    )
                    continue
                if name == key:
                    if v in ids:
                        yield issue("duplicate_id", name, v, severity="Error")
                    ids.add(v)
                if name in numeric or isinstance(v, float):
                    try:
                        number = Decimal(str(v))
                        if not number.is_finite():
                            yield issue("nonfinite", name, v, severity="Critical")
                        elif (
                            isinstance(v, str)
                            and name != key
                            and (advanced or not applying)
                        ):
                            changes[name] = (
                                format(number, "f")
                                if abs(number.adjusted()) < 300
                                else v
                            )
                    except InvalidOperation:
                        yield issue("type", name, v, severity="Error")
                elif (
                    isinstance(v, str)
                    and name != key
                    and name not in ("fid", "id", "point_number")
                ):
                    text = v.strip()
                    if advanced or not applying:
                        method = o.get("transform", "trim")
                        if method != "trim":
                            text = getattr(text, method)()
                        text = tables.get(name, {}).get(text, text)
                    changes[name] = text
                if name in changes and changes[name] != v:
                    yield issue(
                        "normalize", name, v, changes[name], "Text policy", correct=True
                    )
            if applying:
                copy = QgsFeature(f)
                copy.setGeometry(g)
                for name, value in changes.items():
                    copy[name] = value
                pending.append(copy)
                if len(pending) >= 512:
                    if not cleaned.dataProvider().addFeatures(pending)[0]:
                        raise ValueError("Copy failed")
                    pending.clear()
        if pending and not cleaned.dataProvider().addFeatures(pending)[0]:
            raise ValueError("Copy failed")
        if not stats["input"]:
            yield (None, "Critical", "empty_layer", "", "", "", "No records")

    def finish(folder):
        stats["output"] = cleaned.featureCount()
        if stats["input"] != stats["output"]:
            raise ValueError("Feature count changed")
        if applying:
            cleaned.updateExtents()
            host.export(cleaned, folder / "cleaned.gpkg", check)
        return stats

    _, counts = document(
        "issues", rows(), destination, o, check, finish=finish, crs=layer.crs().authid()
    )
    return {"layer": cleaned}, {**counts, **stats}
