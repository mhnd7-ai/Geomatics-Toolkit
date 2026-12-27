"""Verified class membership for an already validated, numeric 4B layer."""

import math
from dataclasses import asdict

from qgis.core import (
    QgsExpression,
    QgsFeatureRequest,
    QgsGraduatedSymbolRenderer,
    QgsRenderContext,
    QgsRendererRange,
    QgsVariantUtils,
)
from qgis.PyQt.QtXml import QDomDocument

from .classification import classify
from .geo_store import GeoError


def _observations(layer, field, check):
    request = QgsFeatureRequest().setFlags(QgsFeatureRequest.NoGeometry)
    request.setSubsetOfAttributes([field], layer.fields())
    for f in layer.getFeatures(request):
        check()
        yield f, None if QgsVariantUtils.isNull(f[field]) else f[field]


def _integer_key(field, bounds):
    # QGIS graduated range endpoints are doubles. Compare fixed-width signed
    # decimal magnitudes as prefixed text before returning a small class index.
    col = QgsExpression.quotedColumnRef(field)
    digits = "('D' || lpad(replace(to_string(@v),'-',''),20,'0'))"

    def le(value):
        limit = math.floor(value)
        literal = f"'D{abs(limit):020d}'"
        if limit < 0:
            return f"(@v < 0 AND {digits} >= {literal})"
        return f"(@v < 0 OR {digits} <= {literal})"

    clauses = [f"WHEN @v IS NULL OR {le(bounds[0] - 1)} THEN NULL"]
    clauses.extend(f"WHEN {le(x)} THEN {i}" for i, x in enumerate(bounds[1:]))
    return f"with_variable('v', {col}, CASE {' '.join(clauses)} ELSE NULL END)"


def graduated(layer, field, options, make_symbol, check):
    fit = classify(
        (v for _, v in _observations(layer, field, check)), check=check, **options
    )
    if not fit.valid or fit.invalid:
        raise GeoError("No usable values or invalid numeric input")
    wide = (
        type(fit.minimum) is int
        and type(fit.maximum) is int
        and max(abs(fit.minimum), abs(fit.maximum)) >= 2**53
    )
    attribute = _integer_key(field, fit.boundaries) if wide else field
    ranges, legend = [], []
    for i, count in enumerate(fit.counts):
        low, high = fit.boundaries[i : i + 2]
        label = fit.labels[i]
        if fit.approximate:
            label = "Approximate Jenks / جينكس تقريبي · " + label
        if fit.effective_classes == 1:
            label += " · Single class / فئة واحدة"
        if count == 0:
            label += " / فارغة"
        sym = make_symbol(i, fit.effective_classes)
        ranges.append(
            QgsRendererRange(i if wide else low, i if wide else high, sym, label)
        )
        legend.append(
            {
                "label": label,
                "lower": low,
                "upper": high,
                "count": count,
                "empty": count == 0,
                "color": sym.color().name(),
            }
        )
    layer.setRenderer(QgsGraduatedSymbolRenderer(attribute, ranges))
    info = dict(
        asdict(fit),
        status=fit.status,
        effective_classes=fit.effective_classes,
        requested_precision=options.get("precision", 2),
        integer_expression=wide,
        exact_boundary_text=[str(x) for x in fit.boundaries],
        std_interval=options.get("std_interval", 1.0)
        if fit.method == "standard_deviation"
        else None,
    )
    verify(layer, field, fit, check)
    return fit, legend, info


def verify(layer, field, fit, check):
    """Check actual native symbol selection, including the NULL path."""
    renderer = layer.renderer()
    context = QgsRenderContext()
    context.expressionContext().setFields(layer.fields())
    renderer.startRender(context, layer.fields())
    try:
        ranges = renderer.ranges()
        keys = [r.uuid() for r in ranges]
        colors = [r.symbol().color() for r in ranges]
        if len(keys) != fit.effective_classes or len(set(keys)) != len(keys):
            raise GeoError("Renderer class count changed")
        seen = 0
        for f, v in _observations(layer, field, check):
            context.expressionContext().setFeature(f)
            index = fit.index(v)
            expected = set() if index is None else {keys[index]}
            symbol = renderer.originalSymbolForFeature(f, context)
            if (
                renderer.legendKeysForFeature(f, context) != expected
                or (symbol is None) != (index is None)
                or (index is not None and symbol.color() != colors[index])
            ):
                raise GeoError(
                    f"Renderer class mismatch at feature {f.id()}. No output published."
                )
            seen += 1
        if seen != fit.valid + fit.missing:
            raise GeoError("Layer count changed")
    finally:
        renderer.stopRender(context)


def reload_verified(layer, path, field, fit, check):
    # QGIS 3.x saves graduated bounds with 15 fixed decimals. Replace just
    # those attributes with round-trip representations in our staged QML.
    doc = QDomDocument()
    if not doc.setContent(path.read_bytes())[0]:
        raise GeoError("Cannot parse generated style")
    nodes = (
        doc.documentElement()
        .firstChildElement("renderer-v2")
        .firstChildElement("ranges")
        .elementsByTagName("range")
    )
    expected = [(r.lowerValue(), r.upperValue()) for r in layer.renderer().ranges()]
    if nodes.count() != len(expected):
        raise GeoError("Unexpected QML ranges")
    for i, (a, b) in enumerate(expected):
        item = nodes.at(i).toElement()
        item.setAttribute("lower", repr(a))
        item.setAttribute("upper", repr(b))
    path.write_bytes(bytes(doc.toByteArray()))
    message, ok = layer.loadNamedStyle(str(path))
    if not ok:
        raise GeoError(message)
    if [
        (r.lowerValue(), r.upperValue()) for r in layer.renderer().ranges()
    ] != expected:
        raise GeoError("QML lost boundary precision")
    verify(layer, field, fit, check)
