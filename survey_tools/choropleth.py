"""Polygon fills for declared, already normalized quantities."""
import math
import re
from dataclasses import asdict
from qgis.core import (QgsExpression, QgsFillSymbol, QgsRendererCategory,
                       QgsCategorizedSymbolRenderer, QgsRenderContext, QgsVariantUtils)
from .classification import classify
from .geo_store import GeoError
from .thematic import intensity_field
from .thematic_classes import _integer_key, _observations

RAMPS = {
    "Blues": "eff3ff 6baed6 08519c", "Greens": "edf8e9 74c476 006d2c",
    "Oranges": "feedde fd8d3c a63603", "Purples": "f2f0f7 9e9ac8 54278f",
    "Viridis": "440154 3b528b 21918c 5ec962 fde725",
    "Cividis": "00224e 434e6c 7d7c78 bcae6c fee838",
    "Blue-Red": "2166ac f7f7f7 b2182b", "Purple-Green": "762a83 f7f7f7 1b7837",
    "Brown-Blue": "8c510a f5f5f5 01665e", "Blue-Orange": "0072b2 f7f7f7 d55e00",
}
DIVERGING = {"Blue-Red", "Purple-Green", "Brown-Blue", "Blue-Orange"}


def number(x):
    return type(x) in (float, int) and abs(x) <= 1.7976931348623157e308


def validate(cfg, field):
    if not isinstance(cfg, dict) or cfg.keys() - {
        "role", "unit", "denominator", "scale", "palette", "colors", "reverse",
        "midpoint", "outline", "width", "opacity", "missing", "zero", "labels",
        "credit", "signed"
    }:
        raise GeoError("Invalid choropleth settings")
    role = cfg.get("role")
    if role not in ("density", "percentage", "rate", "ratio") or not intensity_field(field):
        raise GeoError("Use a precomputed intensity, never IDs or raw totals")
    for key in ("unit", "credit"):
        if not isinstance(cfg.get(key), str) or not cfg[key].strip():
            raise GeoError("Declare unit and source credit")
    if role == "percentage":
        if not number(cfg.get("scale")) or cfg["scale"] not in (1, 100):
            raise GeoError("Declare percentage scale 1 or 100")
    elif "scale" in cfg:
        raise GeoError("Scale only applies to percentages")
    if any(type(cfg.get(k, False)) is not bool for k in ("reverse", "signed")):
        raise GeoError("Expected boolean option")
    if cfg.get("signed") and role not in ("rate", "ratio"):
        raise GeoError("Signed values require rate or ratio")
    d = cfg.get("denominator")
    if not ((number(d) and d > 0) or (isinstance(d, str) and d.strip() and d != field)):
        raise GeoError("Declare a positive base or denominator field")
    return "density" if role == "density" else "rate"


def color(x):
    if not isinstance(x, str) or not re.fullmatch("#[0-9a-fA-F]{6}", x):
        raise GeoError("Expected #RRGGBB")
    return x.lower()


def ramp(cfg, fit):
    name = cfg.get("palette", "Blues")
    if not isinstance(name, str) or name not in RAMPS:
        raise GeoError("Unknown palette")
    stops = cfg.get("colors", ["#" + x for x in RAMPS[name].split()])
    if not isinstance(stops, list) or not 2 <= len(stops) <= 12:
        raise GeoError("Expected 2 to 12 color stops")
    stops = [color(c) for c in stops]
    if cfg.get("reverse"):
        stops.reverse()
    n = fit.effective_classes
    positions = [i / max(1, n - 1) for i in range(n)]
    if name in DIVERGING:
        m = cfg.get("midpoint", 0)
        if not number(m) or not fit.minimum < m < fit.maximum or len(stops) % 2 == 0:
            raise GeoError("Use an interior midpoint and odd number of stops")
        # Keep fitted breaks. A class spanning the center uses the neutral stop.
        low = sum(x <= m for x in fit.boundaries[1:])
        high = sum(x >= m for x in fit.boundaries[:-1])
        positions = ([i / (2 * low) for i in range(low)] + [0.5] * (n-low-high)
                     + [1 - i / (2 * high) for i in reversed(range(high))])
    elif "midpoint" in cfg:
        raise GeoError("Choose a diverging palette for a midpoint")
    result = []
    for pos in positions:
        x = pos * (len(stops)-1)
        i = min(int(x), len(stops)-2)
        a, b = stops[i:i+2]
        result.append("#" + "".join(f"{round(int(a[j:j+2],16)*(1-x+i)+int(b[j:j+2],16)*(x-i)):02x}"
                                    for j in (1, 3, 5)))
    return result


def style(layer, field, options, cfg, check):
    d = cfg["denominator"]
    if isinstance(d, str):
        if layer.fields().indexOf(d) < 0 or not layer.fields().field(d).isNumeric():
            raise GeoError("Unknown or nonnumeric denominator")
        for f in layer.getFeatures():
            check()
            if not QgsVariantUtils.isNull(f[field]) and (not number(f[d]) or f[d] <= 0):
                raise GeoError("Missing or nonpositive denominator")
    if options.get("method") == "manual":
        # Interior limits define the bins, even when auto_classes is enabled.
        options = dict(options, classes=len(options.get("breaks") or ()) + 1)
    elif options.get("classes") == "auto":
        options = dict(options, classes=min(12, max(2, math.ceil(math.log2(layer.featureCount()) + 1))))
    fit = classify((v for _, v in _observations(layer, field, check)), check=check, **options)
    if (not fit.valid or fit.invalid or (fit.minimum < 0 and not cfg.get("signed"))
            or ("scale" in cfg and fit.maximum > cfg["scale"])):
        raise GeoError("Quantity outside declared domain")
    width, opacity = cfg.get("width", .2), cfg.get("opacity", 1)
    if not number(width) or not 0 <= width <= 5 or not number(opacity) or not 0 < opacity <= 1:
        raise GeoError("Invalid width or opacity")
    labels = cfg.get("labels", list(fit.labels))
    if (not isinstance(labels, list) or len(labels) != fit.effective_classes
            or any(not isinstance(x, str) or not x.strip() for x in labels)):
        raise GeoError("Provide one label per effective class")
    legend = [dict(key=f"c{i}", label=label, color=ink, count=0)
              for i, (label, ink) in enumerate(zip(labels, ramp(cfg, fit)))]
    col = QgsExpression.quotedColumnRef(field)
    expr = f"CASE WHEN {col} IS NULL THEN 'missing' "
    if "zero" in cfg:
        legend.append(dict(key="zero", label="0", color=color(cfg["zero"]), count=0))
        expr += f"WHEN {col} = 0 THEN 'zero' "
    legend.append(dict(key="missing", label="No data / بلا بيانات",
                       color=color(cfg.get("missing", "#bdbdbd")), count=0))
    if any(len({e[k] for e in legend}) != len(legend) for k in ("label", "color")):
        raise GeoError("Legend colors and labels must be distinct")
    if all(type(x) is int for x in (fit.minimum, fit.maximum)) and max(abs(fit.minimum), abs(fit.maximum)) >= 2**53:
        expr += "ELSE 'c' || to_string(" + _integer_key(field, fit.boundaries) + ") END"
    else:
        expr += " ".join(f"WHEN {col} <= {x} THEN 'c{i}'" for i, x in enumerate(fit.boundaries[1:])) + " END"
    categories = []
    for item in legend:
        sym = QgsFillSymbol.createSimple(dict(color=item["color"], outline_color=color(cfg.get("outline", "#444444")),
                                              outline_width=str(width), outline_style="solid" if width else "no"))
        sym.setOpacity(opacity)
        categories.append(QgsRendererCategory(item["key"], sym, item["label"]))
    layer.setRenderer(QgsCategorizedSymbolRenderer(expr, categories))
    verify(layer, field, fit, legend, check)
    return fit, legend, asdict(fit)


def verify(layer, field, fit, legend, check):
    renderer = layer.renderer()
    ctx = QgsRenderContext()
    lookup = {e["key"]: e for e in legend}
    counts = dict.fromkeys(lookup, 0)
    renderer.startRender(ctx, layer.fields())
    try:
        ctx.expressionContext().setFields(layer.fields())
        for f, v in _observations(layer, field, check):
            ctx.expressionContext().setFeature(f)
            key = "missing" if v is None else "zero" if v == 0 and "zero" in lookup else f"c{fit.index(v)}"
            sym = renderer.originalSymbolForFeature(f, ctx)
            if not sym or sym.color().name() != lookup[key]["color"]:
                raise GeoError("Native classification mismatch")
            counts[key] += 1
    finally:
        renderer.stopRender(ctx)
    for k, count in counts.items():
        lookup[k]["count"] = count
