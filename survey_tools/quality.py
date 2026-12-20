"""Inspect worker-owned layers. Nearness is a warning, never a merge rule."""

import math
import hashlib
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


def review(host, layer, destination, options, check, areas=None, gate=False):
    o = policy(options)
    mode = o.get("mode", "preview")
    if gate and mode != "preview":
        raise ValueError("Validation cannot modify")
    advanced = mode == "advanced"
    applying = mode != "preview"
    selected = set(o.get("accepted", []))
    remaining = selected.copy()
    fields = layer.fields()
    names = fields.names()
    key = o.get("id") or next(
        (k for k in ("point_number", "id", "fid") if k in names), None
    )
    required = set(o.get("required", []))
    numeric = set(o.get("numeric", []))
    numeric.update(o.get("ranges", {}))
    numeric.update(o[k] for k in ("count", "population") if k in o)
    tables = o.get("replacements", {})
    configured = (
        set(o.get("formats", {}))
        | required
        | numeric
        | set(tables)
        | ({key} if key else set())
    )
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
    positions = {}
    tolerance = o.get("near", 0)
    from qgis.core import (
        QgsDistanceArea,
        QgsCoordinateTransformContext,
        QgsUnitTypes,
        QgsPointXY,
        Qgis,
    )

    geodesic = None
    if o.get("near_m"):
        crs = layer.crs()
        if (
            not crs.isValid()
            or layer.geometryType() != 0
            or QgsWkbTypes.isMultiType(layer.wkbType())
        ):
            raise ValueError("Metric proximity requires referenced single points")
        tolerance = o["near_m"]
        if crs.isGeographic():
            geodesic = QgsDistanceArea()
            geodesic.setSourceCrs(crs, QgsCoordinateTransformContext())
            if not geodesic.setEllipsoid(crs.ellipsoidAcronym()):
                raise ValueError("Missing ellipsoid")
            # Minimum meridional radius bounds angular separation from above.
            radius = geodesic.ellipsoidSemiMinor() ** 2 / geodesic.ellipsoidSemiMajor()
        else:
            if crs.mapUnits() == Qgis.DistanceUnit.Unknown:
                raise ValueError("Unknown linear units")
            tolerance *= QgsUnitTypes.fromUnitToUnitFactor(
                Qgis.DistanceUnit.Meters, crs.mapUnits()
            )
    sliver = o.get("sliver_area", 0)
    equivalent = QgsSpatialIndex(QgsSpatialIndex.FlagStoreFeatureGeometries)
    ordinals = {}
    spatial = (
        QgsSpatialIndex(QgsSpatialIndex.FlagStoreFeatureGeometries)
        if tolerance
        else None
    )

    from .workflow import UnsafeData
    from qgis.core import QgsVectorLayer, Qgis

    polygons = QgsSpatialIndex(QgsSpatialIndex.FlagStoreFeatureGeometries)
    markers = QgsVectorLayer(
        "Point?field=source_id:string&field=severity:string&field=category:string",
        "issues",
        "memory",
    )
    markers.setCrs(layer.crs())

    reference = layer.crs().toWkt()

    def rows():
        if (
            not layer.crs().isValid()
            or o.get("expected_crs", layer.crs().authid()) != layer.crs().authid()
            or (
                o.get("units") == "m"
                and layer.crs().mapUnits() != Qgis.DistanceUnit.Meters
            )
            or (o.get("units") == "degrees" and not layer.crs().isGeographic())
        ):
            stats["Critical"] += 1
            yield (None, "Critical", "crs", "", "", "", "Check units and reference")
        if areas is not None:
            if areas.crs() != layer.crs() or areas.geometryType() != 2:
                raise UnsafeData("Coverage CRS or geometry")
            zones = QgsSpatialIndex(QgsSpatialIndex.FlagStoreFeatureGeometries)
            boundaries = []
            for zone in areas.getFeatures():
                check()
                if zone.geometry().isEmpty() or not zone.geometry().isGeosValid():
                    raise UnsafeData("Invalid coverage")
                zones.addFeature(zone)
                boundaries.append(zone.geometry())
            if not boundaries:
                raise UnsafeData("Empty coverage")
            coverage = coverage_left = QgsGeometry.unaryUnion(boundaries)

        pending = []
        for f in layer.getFeatures():
            check()
            stats["input"] += 1
            fid = f.id()
            g = f.geometry()
            if spatial or o.get("overlaps"):
                ordinals[fid] = stats["input"]
            changes = {}
            snapshot = None
            allowed = False

            def issue(
                code,
                field="",
                old="",
                new="",
                reason="Review",
                severity="Warning",
                correct=False,
            ):
                nonlocal allowed, snapshot
                token = ""
                action = "review"
                allowed = False
                if correct:
                    if snapshot is None:
                        snapshot = (
                            fid,
                            reference,
                            tuple(names),
                            bytes(f.geometry().asWkb()),
                            f.attributes(),
                        )
                    token = hashlib.sha256(
                        repr((snapshot, code, field, old, new)).encode()
                    ).hexdigest()
                    allowed = applying and ("accepted" not in o or token in selected)
                    remaining.discard(token)
                    safe = code == "normalize" and str(old).strip() == new
                    action = (
                        ("manual" if "accepted" in o or advanced else "auto")
                        if allowed
                        else (
                            "rejected" if applying else "safe" if safe else "approval"
                        )
                    )
                stats[severity] += 1
                if correct:
                    stats["proposed"] += 1
                    if allowed:
                        stats["applied"] += 1
                if not g.isEmpty():
                    point = g.pointOnSurface()
                    if not point.isEmpty():
                        marker = QgsFeature(markers.fields())
                        marker.setGeometry(point)
                        marker.setAttributes([str(fid), severity, code])
                        if not markers.dataProvider().addFeature(marker):
                            raise ValueError("Marker failed")
                return (
                    fid,
                    severity,
                    code,
                    field,
                    str(old),
                    str(new),
                    reason,
                    action,
                    token,
                    stats["input"],
                )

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
                        if allowed:
                            g = fixed
                        elif applying:
                            raise UnsafeData("Repair not approved")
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
                    if g.type() != 0 and g.isGeosValid():
                        for previous in equivalent.intersects(g.boundingBox()):
                            check()
                            peer = equivalent.geometry(previous)
                            if (
                                peer.boundingBox() == g.boundingBox()
                                and peer.isGeosEqual(g)
                            ):
                                yield issue("duplicate_geometry", severity="Error")
                                break
                        equivalent.addFeature(f)
                    elif location in positions:
                        yield issue("duplicate_geometry", severity="Error")
                        if (
                            "vertical_tolerance" in o
                            and len(vertices) == 1
                            and abs(positions[location] - vertices[0].z())
                            > o["vertical_tolerance"]
                        ):
                            yield issue("vertical_difference", severity="Error")
                    if g.type() == 0:
                        positions.setdefault(
                            location, vertices[0].z() if len(vertices) == 1 else None
                        )
                    if spatial is not None:
                        if geodesic:
                            from qgis.core import QgsRectangle

                            p = vertices[0]
                            arc = math.degrees(tolerance / radius)
                            edge = abs(p.y()) + arc
                            dx = (
                                180
                                if edge >= 90
                                else min(180, arc / math.cos(math.radians(edge)))
                            )
                            candidates = set()
                            for shift in (0, 360, -360):
                                x = p.x() + shift
                                candidates.update(
                                    spatial.intersects(
                                        QgsRectangle(
                                            x - dx, p.y() - arc, x + dx, p.y() + arc
                                        )
                                    )
                                )
                        else:
                            candidates = spatial.intersects(
                                g.boundingBox().buffered(tolerance)
                            )
                        for other in candidates:
                            check()
                            distance = (
                                geodesic.measureLine(
                                    QgsPointXY(p), spatial.geometry(other).asPoint()
                                )
                                if geodesic
                                else g.distance(spatial.geometry(other))
                            )
                            if not math.isfinite(distance) or distance < 0:
                                raise ValueError("Distance failed")
                            if (
                                distance <= tolerance
                                and "vertical_tolerance" in o
                                and len(vertices) == 1
                            ):
                                z = next(spatial.geometry(other).vertices()).z()
                                if (
                                    distance > 0
                                    and abs(z - vertices[0].z())
                                    > o["vertical_tolerance"]
                                ):
                                    yield issue("vertical_difference", severity="Error")
                            if 0 < distance <= tolerance:
                                yield issue(
                                    "near",
                                    "geometry",
                                    ordinals[other],
                                    reason="Metre threshold"
                                    if o.get("near_m")
                                    else "XY in layer units",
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
                            if allowed and valid:
                                g = fixed
            if not g.isEmpty():
                if o.get("single") and g.isMultipart():
                    yield issue("multipart", severity="Error")
                if (
                    o.get("geometry")
                    and QgsWkbTypes.geometryDisplayString(g.type()).lower()
                    != o["geometry"]
                ):
                    yield issue("geometry_type", severity="Critical")
                if "bounds" in o:
                    xmin, ymin, xmax, ymax = o["bounds"]
                    if any(
                        not (xmin <= p.x() <= xmax and ymin <= p.y() <= ymax)
                        for p in vertices
                    ):
                        swapped = all(
                            xmin <= p.y() <= xmax and ymin <= p.x() <= ymax
                            for p in vertices
                        )
                        yield issue(
                            "possible_axis_swap" if swapped else "outside_bounds",
                            severity="Error",
                        )
                if "z_range" in o or "vertical" in o or "vertical_tolerance" in o:
                    if not o.get("vertical"):
                        yield issue("vertical_reference", severity="Error")
                    for p in vertices:
                        if not math.isfinite(p.z()):
                            yield issue("missing_z", severity="Error")
                            break
                        if (
                            "z_range" in o
                            and not o["z_range"][0] <= p.z() <= o["z_range"][1]
                        ):
                            yield issue("z_range", severity="Error")
                            break
                if o.get("overlaps") and g.isGeosValid() and g.type() == 2:
                    for other in polygons.intersects(g.boundingBox()):
                        check()
                        overlap = g.intersection(polygons.geometry(other))
                        if overlap.lastError():
                            raise ValueError("Intersection failed")
                        if overlap.area() > sliver:
                            yield issue(
                                "overlap", "geometry", ordinals[other], severity="Error"
                            )
                    polygons.addFeature(f)
                if areas is not None and g.isGeosValid():
                    if g.type() == 2:
                        if not coverage.contains(g) and not coverage.equals(g):
                            yield issue("outside", severity="Error")
                        coverage_left = coverage_left.difference(g)
                        if coverage_left.lastError():
                            raise ValueError("Overlay failed")
                    else:
                        hits = [
                            zones.geometry(i)
                            for i in zones.intersects(g.boundingBox())
                            if zones.geometry(i).intersects(g)
                        ]
                        if not hits:
                            yield issue("unassigned", severity="Error")
                        elif len(hits) > 1 or not hits[0].contains(g):
                            yield issue("ambiguous", severity="Error")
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
                fmt = o.get("formats", {}).get(name)
                if (
                    fmt
                    and not dict(
                        text=isinstance(v, str),
                        integer=type(v) is int,
                        number=type(v) in (int, float),
                        digits=str(v).isdigit(),
                    )[fmt]
                ):
                    yield issue("format", name, v, severity="Error")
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
                            name in o.get("ranges", {})
                            and not o["ranges"][name][0]
                            <= number
                            <= o["ranges"][name][1]
                        ):
                            yield issue("range", name, v, severity="Error")
                        elif name in (o.get("population"), o.get("count")) and (
                            number < 0 or number != number.to_integral_value()
                        ):
                            yield issue("invalid_count", name, v, severity="Error")
                        elif (
                            isinstance(v, str)
                            and name != key
                            and name not in ("id", "fid", "point_number")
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
                    if not allowed:
                        changes.pop(name)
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
        if (
            areas is not None
            and layer.geometryType() == 2
            and coverage_left.area() > sliver
        ):
            stats["Error"] += 1
            yield (
                None,
                "Error",
                "gap",
                "area",
                coverage_left.area(),
                "",
                "Squared layer units",
            )
        if stats["input"] and not sum(
            stats[k] for k in ("Warning", "Error", "Critical")
        ):
            stats["Information"] += 1
            yield (
                None,
                "Information",
                "checked",
                "",
                "",
                "",
                "No findings under selected rules",
            )
        if not stats["input"]:
            stats["Critical"] += 1
            yield (None, "Critical", "empty_layer", "", "", "", "No records")

    def finish(folder):
        if remaining:
            raise ValueError("Review expired. Preview again")
        stats["output"] = cleaned.featureCount()
        if stats["input"] != stats["output"]:
            raise ValueError("Feature count changed")
        if applying and not stats["Critical"]:
            cleaned.updateExtents()
            host.export(cleaned, folder / "cleaned.gpkg", check)
        if markers.featureCount() and markers.crs().isValid():
            host.export(markers, folder / "issues.gpkg", check)
        return stats

    _, counts = document(
        "issues",
        (row if len(row) == 10 else (*row, "review", "", 0) for row in rows()),
        destination,
        o,
        check,
        finish=finish,
        inserts=[(layer, "Before / قبل", markers)]
        + ([(cleaned, "After / بعد", None)] if applying else []),
        crs=layer.crs().authid(),
    )
    if ((gate or applying) and stats["Critical"]) or (
        gate and o.get("stop") == "errors" and stats["Error"]
    ):
        raise UnsafeData("Validation blocked")
    return {"layer": cleaned}, {**counts, **stats, "crs": layer.crs().authid()}
