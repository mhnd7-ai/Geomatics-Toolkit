"""Private canvas geometry conversions. Input coordinates are never mutated."""
from math import ceil, floor, isfinite

from qgis.core import QgsGeometry, QgsPointXY, QgsRectangle

from .geo_store import GeoError


def longitude(x):
    return x if -180 <= x <= 180 else (x + 180) % 360 - 180


def strips(g):
    """Cut a continuous longitude polygon into canonical WGS84 world strips."""
    b = g.boundingBox()
    if not b.isFinite() or b.width() > 360.000001 or not g.isGeosValid():
        raise GeoError("Ambiguous world selection")
    if b.xMinimum() >= -180 and b.xMaximum() <= 180 and b.yMinimum() >= -90 and b.yMaximum() <= 90:
        return g
    pieces = []
    for i in range(floor((b.xMinimum()+180)/360), ceil((b.xMaximum()+180)/360)):
        offset = 360*i
        box = QgsRectangle(offset-180, -90, offset+180, 90)
        part = g.intersection(QgsGeometry.fromRect(box))
        if part.lastError():
            raise GeoError("Cannot cut longitude seam")
        if not part.isEmpty() and part.type() == 2 and part.area() > 0:
            if int(part.translate(-offset, 0)):
                raise GeoError("Invalid world offset")
            pieces.append(part)
    if not pieces:
        raise GeoError("Outside geographic extent")
    result = QgsGeometry.unaryUnion(pieces)
    if result.isEmpty() or result.lastError() or not result.isGeosValid():
        raise GeoError("Invalid wrapped selection")
    return result


def projected_ring(ring, inverse, pole):
    points = []
    for vertex in ring:
        if pole and vertex.x() == vertex.y() == 0:
            raise GeoError("Draw around the pole rather than through its singularity")
        p = inverse.transform(vertex)
        if not isfinite(p.x()) or not -90 <= p.y() <= 90:
            raise GeoError("Outside projection")
        x = p.x()
        if points:
            x += 360 * round((points[-1].x() - x) / 360)
        points.append(QgsPointXY(x, p.y()))
    if abs(points[-1].x() - points[0].x()) > 180:
        if not pole:
            raise GeoError("Ambiguous projected world")
        # The two longitudes at the projection pole denote the same point.
        points += [QgsPointXY(points[-1].x(), pole),
                   QgsPointXY((points[-1].x()+points[0].x())/2, pole),
                   QgsPointXY(points[0].x(), pole), points[0]]
    else:
        points[-1] = points[0]
    return strips(QgsGeometry.fromPolygonXY([points]))


def capture(g, code, inverse):
    if g.isEmpty() or not g.boundingBox().isFinite():
        raise GeoError("Empty drawing")
    if g.type() == 0:
        p = g.asPoint() if code == 4326 else inverse.transform(g.asPoint())
        if not isfinite(p.x()) or not -90 <= p.y() <= 90:
            raise GeoError("Outside geographic extent")
        return QgsGeometry.fromPointXY(QgsPointXY(longitude(p.x()), p.y()))
    if g.type() != 2 or not g.isGeosValid():
        raise GeoError("Invalid drawing")
    if code == 4326:
        return strips(g)
    pole = {3413: 90, 3031: -90}.get(code)
    if not pole and code != 3832:
        raise GeoError("Unexpected canvas projection")
    if g.length() > 100000000 or g.constGet().nCoordinates() > 100000:
        raise GeoError("Drawing exceeds preview budget")
    # Sample straight canvas edges before reversing the nonlinear projection.
    dense = g.densifyByDistance(5000)
    pieces = []
    for rings in dense.asMultiPolygon() if dense.isMultipart() else [dense.asPolygon()]:
        shell = projected_ring(rings[0], inverse, pole)
        for hole in rings[1:]:
            shell = shell.difference(projected_ring(hole, inverse, pole))
        pieces.append(shell)
    result = QgsGeometry.unaryUnion(pieces)
    if result.isEmpty() or result.lastError() or not result.isGeosValid():
        raise GeoError("Invalid projected drawing")
    return result


def compact_extent(shapes, rect):
    """Omit the largest empty longitude gap between component envelopes."""
    spans = sorted((b.xMinimum(), b.xMaximum()) for g in shapes
                   for part in g.asGeometryCollection() for b in [part.boundingBox()])
    if not spans:
        return rect
    right = spans[0][1]
    best = (360 - rect.width(), rect.xMinimum())
    for lo, hi in spans[1:]:
        if lo - right > best[0]:
            best = (lo - right, lo)
        right = max(right, hi)
    gap, start = best
    end = start + 360 - gap
    if start + end > 360:
        start, end = start - 360, end - 360
    return QgsRectangle(start, rect.yMinimum(), end, rect.yMaximum())
