"""Area-proportional circles for audited count data."""

import math
import re
import sys
from qgis.core import (
    QgsCategorizedSymbolRenderer,
    QgsCentroidFillSymbolLayer,
    QgsExpression,
    QgsFillSymbol,
    QgsMarkerSymbol,
    QgsProperty,
    QgsRendererCategory,
    QgsRenderContext,
    QgsVectorSimplifyMethod,
    QgsWkbTypes,
)
from .geo_store import GeoError
from .thematic_classes import _observations


def scale(observed, diameter, reference, minimum):
    maximum = observed if reference is None else reference
    for value in (maximum, minimum):
        if type(value) not in (int, float) or not abs(value) <= sys.float_info.max:
            raise GeoError("Use finite numeric scale settings")
    if maximum < observed or maximum <= 0:
        raise GeoError(
            "Reference must cover every count / القيمة المرجعية أقل من أكبر عدد"
        )
    if not 0 <= minimum <= diameter:
        raise GeoError("Minimum diameter must be between zero and maximum diameter")
    return dict(
        maximum=maximum,
        observed_maximum=observed,
        mode="automatic" if reference is None else "shared",
        diameter_mm=diameter,
        minimum_mm=minimum,
        formula="max(minimum_mm, diameter_mm * sqrt(count / maximum))",
    )


def marker_for(shape, ink, size):
    return QgsMarkerSymbol.createSimple(
        dict(
            name=shape,
            color=ink,
            outline_color=ink,
            size=str(size),
            outline_style="solid" if shape == "diamond" else "no",
            outline_width="0.35",
        )
    )


def anchor_symbol(marker):
    center = QgsCentroidFillSymbolLayer()
    center.setPointOnSurface(True)
    center.setPointOnAllParts(False)
    center.setSubSymbol(marker)
    return QgsFillSymbol([center])


def apply(layer, field, maximum, diameter, palette, check, minimum=0):
    if re.search(r"(^|_)(fid|id|identifier|code)($|_)", field, re.I):
        raise GeoError("Choose a count, not an identifier")
    if QgsWkbTypes.flatType(layer.wkbType()) == QgsWkbTypes.MultiPoint:
        raise GeoError("Choose single points to avoid repeating the count")
    if int(layer.geometryType()) == 2:
        # Keep the native surface anchor identical in the probe and the map job.
        method = layer.simplifyMethod()
        method.setSimplifyHints(QgsVectorSimplifyMethod.NoSimplification)
        layer.setSimplifyMethod(method)
    col = QgsExpression.quotedColumnRef(field)
    expr = f"CASE WHEN {col} IS NULL THEN 'missing' WHEN {col}=0 THEN 'zero' ELSE 'positive' END"
    size = f"{float(diameter)} * sqrt({col} / {maximum})"
    if minimum:
        size = f"max({float(minimum)}, {size})"
    categories, legend = [], []
    for key, label, shape, ink in (
        ("positive", "Count / العدد", "circle", ("#2166ac", "#008675")[palette]),
        ("zero", "0", "diamond", "#b35806"),
        ("missing", "No data / بلا بيانات", "square", "#777777"),
    ):
        marker = marker_for(shape, ink, 2)
        if key == "positive":
            marker.setDataDefinedSize(QgsProperty.fromExpression(size))
        symbol = anchor_symbol(marker) if int(layer.geometryType()) == 2 else marker
        categories.append(QgsRendererCategory(key, symbol, label))
        legend.append(dict(key=key, label=label, shape=shape, color=ink))
    layer.setRenderer(QgsCategorizedSymbolRenderer(expr, categories))
    verify(layer, field, maximum, diameter, legend, check, minimum)
    return legend


def verify(layer, field, maximum, diameter, legend, check, minimum=0):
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
                actual, ok = marker.dataDefinedSize().valueAsDouble(
                    ctx.expressionContext()
                )
                if not ok or not math.isclose(
                    actual, max(minimum, diameter * math.sqrt(value / maximum))
                ):
                    raise GeoError("Incorrect circle diameter")
    finally:
        renderer.stopRender(ctx)
    for row, count in zip(legend, counts):
        row["count"] = count
