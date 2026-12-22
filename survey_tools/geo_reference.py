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
