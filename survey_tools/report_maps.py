"""Vector inserts in the existing paginated report. No project mutation."""

from qgis.PyQt.QtCore import QRectF, Qt
from qgis.PyQt.QtGui import QColor, QPen, QPolygonF
from qgis.core import Qgis, QgsRectangle
from .atlas import frame, extent_for
from .pages import text, INK, ACCENT, PAPER


def draw(p, layer, caption, options, page, check, overlay=None, details=None):
    ar = options.get("language") == "ar"
    crs = layer.crs()
    if not crs.isValid() or overlay is not None and overlay.crs() != crs:
        raise ValueError("Inconsistent map CRS")
    context = layer
    if "selected" in options:
        from qgis.core import QgsFeatureRequest

        ids = set(options["selected"])
        if overlay is not None or not ids:
            raise ValueError("Select main features without overlays")
        layer = layer.materialize(QgsFeatureRequest().setFilterFids(list(ids)))
        if layer.featureCount() != len(ids):
            raise ValueError("Missing selected feature")
    bounds = QgsRectangle(layer.extent())
    if overlay is not None and overlay.featureCount():
        bounds.combineExtentWith(overlay.extent())
    if not bounds.width() and not bounds.height():
        bounds.grow(0.001 if crs.isGeographic() else 1)
    extent = extent_for(bounds, 12, None)
    p.fillRect(0, 0, 2100, 310, QColor(INK))
    text(p, 100, 35, 1900, 120, options.get("title", caption), 61, "white", True, ar)
    text(
        p,
        100,
        165,
        1900,
        90,
        options.get("project", "") + "   " + crs.authid(),
        40,
        PAPER,
        False,
        ar,
    )
    box = QRectF(150, 560, 1800, 1400)
    p.fillRect(box, QColor(PAPER))
    polygon, project = frame(p, extent, box)
    if options.get("grid"):
        p.setPen(QPen(QColor("#b8d1cf"), 2))
        for i in range(1, 5):
            p.drawLine(150 + 360 * i, 560, 150 + 360 * i, 1960)
            p.drawLine(150, 560 + 280 * i, 1950, 560 + 280 * i)
            text(
                p,
                40 + 360 * i,
                1960,
                320,
                90,
                f"{extent.xMinimum() + extent.width() * i / 5:.5f}",
                25,
            )
            text(
                p,
                155,
                560 + 280 * i,
                300,
                55,
                f"{extent.yMaximum() - extent.height() * i / 5:.5f}",
                25,
            )
    labels = []
    highlights = set(options.get("highlight", []))
    for current in (layer, overlay):
        if current is None:
            continue
        for f in current.getFeatures():
            check()
            g = f.geometry()
            if g.isEmpty():
                continue
            marked = f.id() in highlights
            color = "#bb4032" if marked or current is overlay else ACCENT
            if "severity" in current.fields().names() and f["severity"] == "Warning":
                color = "#b86a09"
            if g.type() == 2:
                fill = "#c1e6de"
                if (
                    options.get("theme")
                    and options["theme"] in current.fields().names()
                ):
                    from qgis.core import QgsVariantUtils

                    v = f[options["theme"]]
                    fill = (
                        "#bbc4ca"
                        if QgsVariantUtils.isNull(v)
                        else "#98d8c6"
                        if v > 0
                        else "#fff2c2"
                    )
                polygon(g, fill, color)
            elif g.type() == 1:
                p.setPen(QPen(QColor(color), 7))
                for part in (
                    g.asMultiPolyline() if g.isMultipart() else [g.asPolyline()]
                ):
                    p.drawPolyline(QPolygonF([project(v) for v in part]))
            else:
                p.setPen(QPen(Qt.white, 4))
                p.setBrush(QColor(color))
                for point in g.vertices():
                    p.drawEllipse(project(point), 17, 17)
            key = options.get("label")
            if key and key in current.fields().names() and len(labels) < 150:
                anchor = g.pointOnSurface()
                if anchor.isEmpty():
                    continue
                loc = project(anchor.asPoint())
                rect = QRectF(loc.x() + 21, loc.y() - 28, 230, 65)
                for dx, dy in (
                    (0, 0),
                    (-275, 0),
                    (0, -72),
                    (-275, 72),
                    (0, 72),
                    (-275, -72),
                ):
                    candidate = rect.translated(dx, dy)
                    if box.contains(candidate) and not any(
                        candidate.intersects(r) for r in labels
                    ):
                        labels.append(candidate)
                        text(
                            p,
                            candidate.x(),
                            candidate.y(),
                            230,
                            65,
                            f[key],
                            32,
                            INK,
                            True,
                            ar,
                        )
                        break
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor(INK), 4))
    p.drawRect(box)
    if options.get("north", True):
        text(p, 1690, 380, 270, 120, "↑  Grid N", 42, INK, True)
    if options.get("scale", True) and crs.mapUnits() == Qgis.DistanceUnit.Meters:
        p.fillRect(150, 2100, 450, 12, QColor(INK))
        text(p, 150, 2120, 720, 90, f"{extent.width() / 4:.7g} m", 36)
    if options.get("overview"):
        inset = QRectF(1570, 2020, 360, 260)
        p.fillRect(inset, QColor(PAPER))
        surroundings = QgsRectangle(context.extent())
        surroundings.combineExtentWith(extent)
        mini, locate = frame(p, extent_for(surroundings, 8, None), inset)
        for feature in context.getFeatures():
            check()
            shape = feature.geometry()
            if shape.isEmpty():
                continue
            if shape.type() == 2:
                mini(shape, "#bbdfdb", ACCENT)
            else:
                p.setPen(QPen(QColor(INK), 2))
                for vertex in shape.vertices():
                    p.drawEllipse(locate(vertex), 3, 3)
        from qgis.core import QgsPointXY

        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor("#bc4028"), 5))
        p.drawRect(
            QRectF(
                locate(QgsPointXY(extent.xMinimum(), extent.yMaximum())),
                locate(QgsPointXY(extent.xMaximum(), extent.yMinimum())),
            )
        )
    if details:
        total, fields, sample = details
        if options.get("layout") == "table":
            for i, row in enumerate([fields] + sample):
                for j, v in enumerate(row[:4]):
                    text(
                        p,
                        150 + (3 - j if ar else j) * 450,
                        2510 + 52 * i,
                        440,
                        50,
                        v,
                        27,
                        INK,
                        i == 0,
                        ar,
                    )
        elif options.get("layout") == "statistics":
            text(
                p,
                150,
                2530,
                1800,
                110,
                (
                    f"إجمالي صفوف التقرير {total}  •  معالم الخريطة {layer.featureCount()}"
                    if ar
                    else f"Report rows {total}  •  Mapped features {layer.featureCount()}"
                ),
                42,
                INK,
                True,
                ar,
            )
    if options.get("legend", True):
        text(
            p,
            150,
            2290,
            1800,
            100,
            ("المعالم • التمييز بالأحمر" if ar else "Features · highlights in red")
            + f"   /   {layer.featureCount()}",
            44,
            ACCENT,
            True,
            ar,
        )
        if options.get("theme"):
            text(
                p,
                150,
                2410,
                1800,
                90,
                options["theme"]
                + "   •   "
                + (
                    "أخضر موجب   أصفر صفر   رمادي مفقود"
                    if ar
                    else "Green positive   Yellow zero   Gray missing"
                ),
                36,
                INK,
                False,
                ar,
            )
    text(
        p,
        150,
        2740,
        1800,
        100,
        f"GEOMATICS   /   {caption}    •    {page}",
        36,
        INK,
        True,
        ar,
    )
