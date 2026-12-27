"""Area-proportional circles for audited count data."""
import math
import re
from qgis.core import (
    QgsCategorizedSymbolRenderer, QgsCentroidFillSymbolLayer, QgsExpression,
    QgsFillSymbol, QgsMarkerSymbol, QgsProperty, QgsRendererCategory,
    QgsRenderContext, QgsWkbTypes,
)
from .geo_store import GeoError
from .thematic_classes import _observations


def apply(layer, field, maximum, diameter, palette, check):
    if re.search(r"(^|_)(fid|id|identifier|code)($|_)", field, re.I):
        raise GeoError("Choose a count, not an identifier")
    if QgsWkbTypes.flatType(layer.wkbType()) == QgsWkbTypes.MultiPoint:
        raise GeoError("Choose single points to avoid repeating the count")
    col = QgsExpression.quotedColumnRef(field)
    expr = f"CASE WHEN {col} IS NULL THEN 'missing' WHEN {col}=0 THEN 'zero' ELSE 'positive' END"
    size = f"{float(diameter)} * sqrt({col} / {maximum})"
    categories, legend = [], []
    for key, label, shape, ink in (
        ("positive", "Count / العدد", "circle", ("#2166ac", "#008675")[palette]),
        ("zero", "0", "diamond", "#b35806"),
        ("missing", "No data / بلا بيانات", "square", "#777777"),
    ):
        marker = QgsMarkerSymbol.createSimple(dict(
            name=shape, color=ink, outline_color=ink, size="2",
            outline_style="solid" if key == "zero" else "no", outline_width="0.35"))
        if key == "positive":
            marker.setDataDefinedSize(QgsProperty.fromExpression(size))
        if int(layer.geometryType()) == 2:
            center = QgsCentroidFillSymbolLayer()
            center.setPointOnSurface(True)
            center.setPointOnAllParts(False)
            center.setSubSymbol(marker)
            symbol = QgsFillSymbol([center])
        else:
            symbol = marker
        categories.append(QgsRendererCategory(key, symbol, label))
        legend.append(dict(key=key, label=label, shape=shape, color=ink))
    layer.setRenderer(QgsCategorizedSymbolRenderer(expr, categories))
    verify(layer, field, maximum, diameter, legend, check)
    return legend


def verify(layer, field, maximum, diameter, legend, check):
    renderer = layer.renderer()
    ctx = QgsRenderContext()
    ctx.expressionContext().setFields(layer.fields())
    renderer.startRender(ctx, layer.fields())
    counts = [0, 0, 0]
    try:
        for f, value in _observations(layer, field, check):
            check()
            ctx.expressionContext().setFeature(f)
            index = 2 if value is None else 1 if value == 0 else 0
            counts[index] += 1
            marker = renderer.originalSymbolForFeature(f, ctx)
            if marker and int(layer.geometryType()) == 2:
                center = marker.symbolLayer(0)
                if not center.pointOnSurface() or center.pointOnAllParts():
                    raise GeoError("Invalid polygon anchor")
                marker = center.subSymbol()
            if not marker or marker.color().name() != legend[index]["color"]:
                raise GeoError("Incorrect count category")
            if index == 0:
                actual, ok = marker.dataDefinedSize().valueAsDouble(ctx.expressionContext())
                if not ok or not math.isclose(actual, diameter * math.sqrt(value / maximum)):
                    raise GeoError("Incorrect circle diameter")
    finally:
        renderer.stopRender(ctx)
    for row, count in zip(legend, counts):
        row["count"] = count
