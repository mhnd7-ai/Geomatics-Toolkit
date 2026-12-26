"""Explicit horizontal coordinate operation selection. Never transform heights implicitly."""

from .geo_store import GeoError


def conversion(source, target, context, meta):
    from qgis.core import QgsCoordinateTransform, QgsDatumTransform

    transform = QgsCoordinateTransform(source, target, context)
    transform.setAllowFallbackTransforms(False)
    transform.setBallparkTransformsAreAppropriate(False)
    if not transform.isValid():
        raise GeoError("Missing horizontal operation")
    details = QgsDatumTransform.operations(source, target)
    configured = context.calculateCoordinateOperation(source, target)
    op = (
        next((d for d in details if d.proj == configured), None)
        if configured
        else next(iter(details), None)
    )
    if op and not op.isAvailable:
        raise GeoError("Preferred transformation unavailable. Check PROJ grids.")
    if op and "ballpark" in op.name.lower():
        raise GeoError("Approximate datum transformation refused")
    if op and not configured:
        transform.setCoordinateOperation(op.proj)
    meta["transformation"] = dict(
        source=source.authid(),
        target=target.authid(),
        operation=op.name if op else configured or None,
        accuracy_m=op.accuracy if op and op.accuracy >= 0 else None,
        grids=[dict(name=g.shortName, available=g.isAvailable) for g in op.grids]
        if op
        else [],
        axis="GIS XY",
        vertical="No vertical transformation",
    )
    return transform


def egm96_height(lon, lat, height, reverse=False):
    """Convert a single WGS84 point in metres using an installed EGM96 grid."""
    import math
    from qgis.core import (
        QgsCoordinateReferenceSystem, QgsCoordinateTransform,
        QgsCoordinateTransformContext, QgsDatumTransform, QgsVector3D,
    )

    if not all(map(math.isfinite, (lon, lat, height))) or abs(lon) > 180 or abs(lat) > 90:
        raise GeoError("Invalid longitude, latitude or height")
    source, target = [QgsCoordinateReferenceSystem.fromEpsgId(i) for i in (4979, 9707)]
    op = next((o for o in QgsDatumTransform.operations(source, target)
               if o.isAvailable and o.grids and "vgridshift" in o.proj
               and all(g.isAvailable for g in o.grids)
               and "ballpark" not in o.name.lower()), None)
    if op is None:
        raise GeoError("EGM96 grid unavailable / شبكة EGM96 غير متاحة")
    tr = QgsCoordinateTransform(source, target, QgsCoordinateTransformContext())
    tr.setCoordinateOperation(op.proj)
    tr.setAllowFallbackTransforms(False)
    tr.setBallparkTransformsAreAppropriate(False)
    if not tr.isValid() or tr.isShortCircuited():
        raise GeoError("No vertical operation")
    from qgis.core import Qgis
    direction = Qgis.TransformDirection.Reverse if reverse else Qgis.TransformDirection.Forward
    result = tr.transform(QgsVector3D(lon, lat, height), direction)
    if tr.fallbackOperationOccurred() or not math.isfinite(result.z()):
        raise GeoError("Height conversion failed")
    return result.z(), [g.shortName for g in op.grids]
