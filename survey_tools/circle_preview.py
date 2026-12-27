"""Preview-space diagnostics and a matching, fixed-DPI proportional key."""

import math
from collections import defaultdict

from qgis.PyQt.QtCore import QPointF, QRect, Qt
from qgis.PyQt.QtGui import QColor, QFont, QFontMetrics, QImage, QPainter
from qgis.core import (
    QgsMarkerSymbol,
    QgsRenderContext,
    QgsSimpleMarkerSymbolLayer,
    QgsVariantUtils,
)
from .geo_store import GeoError
from .proportional import anchor_symbol, marker_for


class _Anchor(QgsSimpleMarkerSymbolLayer):
    """Let the native centroid fill choose the actual part and surface point."""

    def renderPoint(self, point, context):
        self.points.append((point.x(), point.y()))


def _index(points, check):
    """Balanced center bounds for crowded cells. Never reorder the input."""
    check()
    left = bottom = math.inf
    right = top = radius = -math.inf
    for i, (x, y, r) in enumerate(points):
        if i % 1024 == 1023:
            check()
        left, right = min(left, x), max(right, x)
        bottom, top = min(bottom, y), max(top, y)
        radius = max(radius, r)
    bounds = (left, bottom, right, top, radius)
    if len(points) <= 16:
        return bounds, points, ()
    axis = 0 if right - left >= top - bottom else 1
    ordered = sorted(points, key=lambda item: item[axis])
    mid = len(ordered) // 2
    return bounds, (), (_index(ordered[:mid], check), _index(ordered[mid:], check))


def _intersects(node, circle, check):
    bounds, points, children = node
    left, bottom, right, top, radius = bounds
    x, y, r = circle
    # Even the largest radius cannot bridge this distance along one axis.
    if max(left - x, x - right, bottom - y, y - top) >= r + radius:
        return False
    if children:
        check()
        return any(_intersects(child, circle, check) for child in children)
    return any(other is not circle and
               math.hypot(x - other[0], y - other[1]) < r + other[2]
               for other in points)


def _overlaps(grid, check):
    # Cell width is the maximum diameter. Count each circle once, stopping at
    # its first neighbour instead of enumerating every pair in dense clusters.
    count = 0
    indexes = {}
    for (i, j), cell in grid.items():
        neighbours = [
            grid.get((i + x, j + y), ()) for x in (0, -1, 1) for y in (0, -1, 1)
        ]
        for index, circle in enumerate(cell):
            check()
            x, y, r = circle
            # Adjacent input features are often spatial neighbours. A positive
            # match is conclusive, otherwise retain the complete grid search.
            if len(cell) > 1:
                u, v, s = cell[index - 1]
                if math.hypot(x - u, y - v) < r + s:
                    count += 1
                    continue
            for group in neighbours:
                # Keep the cheap early hit for coincident clusters. Build a
                # tree only if a large cell actually needs a deeper search.
                found = False
                for n, other in enumerate(group):
                    if n == 16 and len(group) > 64:
                        key = id(group)
                        if key not in indexes:
                            indexes[key] = _index(group, check)
                        found = _intersects(indexes[key], circle, check)
                        break
                    u, v, s = other
                    if other is not circle and math.hypot(x - u, y - v) < r + s:
                        found = True
                        break
                if found:
                    count += 1
                    break
    return count


def diagnose(layer, field, settings, report, check):
    scale = report["scale"]
    scale["dpi"] = settings.outputDpi()
    factor = scale["dpi"] / 25.4
    width = scale["diameter_mm"] * factor
    grid = defaultdict(list)
    tiny = adjusted = subpixel = 0
    ctx = QgsRenderContext.fromMapSettings(settings)
    ctx.expressionContext().setFields(layer.fields())
    probe = _Anchor()
    symbol = QgsMarkerSymbol([probe])
    if int(layer.geometryType()) == 2:
        symbol = anchor_symbol(symbol)
    symbol.startRender(ctx, layer.fields())
    try:
        for f in layer.getFeatures():
            check()
            value = f[field]
            if QgsVariantUtils.isNull(value) or value == 0:
                continue
            probe.points = []
            ctx.expressionContext().setFeature(f)
            symbol.renderFeature(f, ctx)
            if len(probe.points) != 1:
                raise GeoError("Expected one preview anchor per count")
            x, y = probe.points[0]
            raw = scale["diameter_mm"] * math.sqrt(value / scale["maximum"])
            pixels = max(raw, scale["minimum_mm"]) * factor
            tiny += raw * factor < 1
            adjusted += raw < scale["minimum_mm"]
            subpixel += pixels < 1
            grid[math.floor(x / width), math.floor(y / width)].append(
                (x, y, pixels / 2)
            )
    finally:
        symbol.stopRender(ctx)
    overlap = _overlaps(grid, check)
    report["visibility"] = dict(
        overlapping=overlap,
        subpixel_before=tiny,
        adjusted=adjusted,
        subpixel_after=subpixel,
    )
    for n, message in (
        (
            overlap,
            "Overlapping circles may obscure counts / تداخل الدوائر قد يحجب الأعداد",
        ),
        (tiny, "Below one pixel before adjustment / أقل من بكسل قبل التعديل"),
        (
            adjusted,
            "Enlarged circles no longer area-proportional / دوائر مكبرة فقدت تناسب المساحة",
        ),
        (subpixel, "Still below one pixel / ما زالت أقل من بكسل"),
    ):
        if n:
            report["warnings"].append(f"{n} · {message}")


def draw_legend(path, legend, scale, check):
    maximum = scale["maximum"]
    dpi = scale["dpi"]
    # Use whole counts at roughly one third, two thirds and full diameter.
    values = sorted(
        {max(1, int(maximum * (i / 3) ** 2)) for i in (1, 2)} | {int(maximum)}
    )
    rows = []
    legend[0]["scale"] = scale
    legend[0]["samples"] = []
    for value in values:
        raw = scale["diameter_mm"] * math.sqrt(value / maximum)
        size = max(raw, scale["minimum_mm"])
        legend[0]["samples"].append(
            dict(value=value, diameter_mm=size, adjusted=size > raw)
        )
        rows.append(
            (
                legend[0],
                size,
                f"{value:,}  ·  {size:.5g} mm" + ("  *" if size > raw else ""),
            )
        )
    for item in legend[1:]:
        item["size_mm"] = 2
        rows.append(
            (item, 2, "0  Zero / صفر" if item["key"] == "zero" else item["label"])
        )
    font = QFont("DejaVu Sans")
    font.setPixelSize(19)
    metrics = QFontMetrics(font)
    width = max(560, 120 + max(metrics.horizontalAdvance(text) for _, _, text in rows))
    image = QImage(width, 104 + 76 * len(rows), QImage.Format_ARGB32_Premultiplied)
    image.setDotsPerMeterX(round(dpi / 0.0254))
    image.setDotsPerMeterY(round(dpi / 0.0254))
    image.fill(QColor("#f7fafc"))
    painter = QPainter(image)
    try:
        painter.setRenderHint(QPainter.Antialiasing)
        ctx = QgsRenderContext.fromQPainter(painter)
        ctx.setScaleFactor(dpi / 25.4)
        painter.setFont(font)
        painter.setPen(QColor("#203953"))
        painter.drawText(
            QRect(0, 0, image.width(), 54),
            Qt.AlignCenter,
            "Count · Diameter   /   العدد · القطر",
        )
        for i, (item, size, text) in enumerate(rows):
            check()
            y = 54 + i * 76
            if not i % 2:
                painter.fillRect(0, y, image.width(), 76, QColor("#e0ebef"))
            marker = marker_for(item["shape"], item["color"], size)
            marker.startRender(ctx)
            try:
                marker.renderPoint(QPointF(52, y + 38), None, ctx)
            finally:
                marker.stopRender(ctx)
            painter.drawText(
                QRect(104, y, width - 110, 76), Qt.AlignVCenter | Qt.AlignLeft, text
            )
        minimum = scale["minimum_mm"]
        note = (
            f"Minimum {minimum:.5g} mm   /   الحد الأدنى"
            if minimum
            else "Scale examples / أمثلة للمقياس"
        )
        painter.drawText(
            QRect(0, image.height() - 50, image.width(), 50), Qt.AlignCenter, note
        )
    finally:
        painter.end()
    if not image.save(str(path), "PNG"):
        raise GeoError("Cannot write circle legend")
