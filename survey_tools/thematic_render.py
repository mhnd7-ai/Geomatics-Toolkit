"""Render a verified layer without changing the active project or input styles."""
import colorsys
import json
from pathlib import Path
from qgis.PyQt.QtCore import QSize
from qgis.PyQt.QtGui import QColor, QImage, QPainter
from qgis.core import (
    QgsCategorizedSymbolRenderer, QgsRendererCategory, QgsSingleSymbolRenderer,
    QgsMarkerSymbol, QgsLineSymbol, QgsFillSymbol, QgsVariantUtils,
    QgsMapSettings, QgsMapRendererCustomPainterJob, QgsRectangle,
)
from .geo_import import vector
from .geo_store import GeoError, filehash
from .pages import collection
from .thematic import plan, read

SHAPES = ("circle", "square", "triangle", "diamond")
PALETTES = (
    ("#0072b2", "#d55e00", "#009e73", "#cc79a7", "#e69f00", "#56b4e9", "#6a51a3", "#80603b"),
    ("#007f80", "#b74136", "#7550a5", "#bd7811", "#36559a", "#67952b", "#ca5483", "#4388af"),
)


def color(index, palette):
    if index < len(PALETTES[palette]):
        return PALETTES[palette][index]
    h = (index * .61803399 + palette * .1) % 1
    return QColor.fromRgbF(*colorsys.hsv_to_rgb(h, .65, .60 if index % 2 else .85)).name()


def symbol(family, ink, shape, size):
    if family == 0:
        return QgsMarkerSymbol.createSimple(dict(name=shape, color=ink, size=str(size),
                                                 outline_color="#ffffff", outline_width="0.22"))
    if family == 1:
        return QgsLineSymbol.createSimple(dict(line_color=ink, line_width="0.65"))
    return QgsFillSymbol.createSimple(dict(color=ink, outline_color="#385365", outline_width="0.18"))


def style(layer, field, palette, shape, size, check):
    family = int(layer.geometryType())
    if not field:
        ink = color(0, palette)
        layer.setRenderer(QgsSingleSymbolRenderer(symbol(family, ink, shape, size)))
        return [dict(label=("Points", "Lines", "Polygons")[family], color=ink, count=layer.featureCount())]
    groups = {}
    missing = 0
    for feature in layer.getFeatures():
        check()
        v = feature[field]
        if QgsVariantUtils.isNull(v) or not str(v).strip():
            missing += 1
            continue
        if not isinstance(v, (str, int, float)) or len(str(v)) > 256:
            raise GeoError("Use short text or numeric categories")
        groups.setdefault(str(v), [v, 0])[1] += 1
        if len(groups) > 32:
            raise GeoError("Too many categories")
    categories, legend = [], []
    for i, label in enumerate(sorted(groups)):
        value, count = groups[label]
        ink = color(i, palette)
        categories.append(QgsRendererCategory(value, symbol(family, ink, shape, size), label))
        legend.append(dict(label=label, color=ink, count=count))
    if missing:
        ink = "#868e96"
        label = "Missing / غير متاح"
        categories.append(QgsRendererCategory(None, symbol(family, ink, shape, size), label))
        legend.append(dict(label=label, color=ink, count=missing, missing=True))
    layer.setRenderer(QgsCategorizedSymbolRenderer(field, categories))
    return legend


def preview(layer, boundary, path, check, inspect=None):
    settings = QgsMapSettings()
    settings.setDestinationCrs(layer.crs())
    settings.setBackgroundColor(QColor("#f7fafc"))
    settings.setOutputSize(QSize(1400, 1000))
    settings.setOutputDpi(120)
    layers = [layer]
    extent = QgsRectangle(layer.extent())
    if boundary is not None:
        if boundary.crs() != layer.crs():
            raise GeoError("Coverage CRS mismatch")
        boundary.setRenderer(QgsSingleSymbolRenderer(symbol(2, "#e0ebef", "", 0)))
        layers.append(boundary)
        extent.combineExtentWith(boundary.extent())
    settings.setLayers(layers)
    extent.scale(1.10)
    settings.setExtent(extent)
    if not settings.hasValidSettings():
        raise GeoError("Invalid map extent")
    check()
    if inspect:
        inspect(layer, settings)
    image = QImage(settings.outputSize(), QImage.Format_ARGB32_Premultiplied)
    image.setDotsPerMeterX(round(120 / .0254))
    image.setDotsPerMeterY(round(120 / .0254))
    painter = QPainter(image)
    try:
        job = QgsMapRendererCustomPainterJob(settings, painter)
        job.renderSynchronously()
        if job.errors():
            raise GeoError("QGIS rendering failed")
    finally:
        painter.end()
    check()
    if not image.save(str(path), "PNG"):
        raise GeoError("Cannot write preview")


def render(source, destination, field="", palette=0, shape="circle", size=3.2,
           check=lambda: None, *, classification=None, choropleth=None, proportional=False,
           reference_maximum=None, minimum_mm=0):
    source = Path(source)
    if shape not in SHAPES or palette not in (0, 1) or not 1 <= size <= 12:
        raise GeoError("Invalid symbol settings")
    if proportional:
        from . import proportional as circles
        if classification is not None or choropleth is not None or shape != "circle":
            raise GeoError("Use circles without classification or polygon fills")
        report = plan(source, field, "count", "proportional", check)
        scale = circles.scale(report["audit"]["maximum"], size, reference_maximum, minimum_mm)
        maximum = scale["maximum"]
        report["scale"] = scale
    elif choropleth is not None:
        from . import choropleth as fills
        if classification is None:
            raise GeoError("Select a classification for polygon fills")
        role = fills.validate(choropleth, field)
        report = plan(source, field, role, "choropleth", check)
        report.update(role=choropleth["role"], settings=choropleth)
    elif classification is not None:
        from .thematic_classes import graduated, reload_verified
        report = plan(source, field, "measurement", "auto", check)
        if report["selected"] != "graduated" and report["audit"].get("minimum") != report["audit"].get("maximum"):
            raise GeoError("Expected a numeric vector field")
    else:
        method = "categorized" if field else "auto"
        report = plan(source, field, "category" if field else "unspecified", method, check)
    if report["selected"] in ("terrain", "raster"):
        raise GeoError("Select a vector layer / اختر طبقة متجهة")
    root = source.parent.parent
    boundary = root / "coverage/data.gpkg"
    digest = read(boundary.parent / "metadata.json")["sha256"]
    if Path(destination).exists():
        raise GeoError("Choose an unused folder")
    with collection(destination, check) as stage:
        layer = vector(source, {}, check)
        backdrop = vector(boundary, {}, check) if source != boundary else None
        inspect = None
        try:
            if proportional:
                legend = circles.apply(layer, field, maximum, size, palette, check, minimum_mm)
                from .circle_preview import diagnose, draw_legend

                def inspect(source_layer, settings):
                    diagnose(source_layer, field, settings, report, check)
                    draw_legend(stage / "legend.png", legend, scale, check)
            elif classification is None:
                legend = style(layer, field, palette, shape, size, check)
            elif choropleth is not None:
                fit, legend, info = fills.style(layer, field, classification, choropleth, check)
                report["classification"] = info
                report["warnings"].extend(fit.warnings)
            else:
                family = int(layer.geometryType())
                if family == 2:
                    from .proportional import anchor_symbol
                    report["placement"] = "point_on_surface"
                    report["warnings"].append(
                        "Graduated markers only. Declare a normalized indicator for area fills. / "
                        "رموز متدرجة فقط. لتلوين المساحات حدّد مؤشرًا نسبيًا ومقامه."
                    )

                def make_symbol(i, n):
                    ink = QColor(color(0, palette)).lighter(100 + round(80 * (n-1-i) / max(1,n-1)))
                    if family == 2:
                        return anchor_symbol(symbol(0, ink.name(), shape, size))
                    return symbol(family, ink.name(), shape, size)
                fit, legend, info = graduated(layer, field, classification, make_symbol, check)
                report["classification"] = info
                report["warnings"].extend(fit.warnings)
            preview(layer, backdrop, stage / "preview.png", check, inspect)
            message, ok = layer.saveNamedStyle(str(stage / "style.qml"))
            if not ok:
                raise GeoError(message)
            if proportional or choropleth is not None:
                message, ok = layer.loadNamedStyle(str(stage / "style.qml"))
                if not ok:
                    raise GeoError(message)
                if proportional:
                    circles.verify(layer, field, maximum, size, legend, check, minimum_mm)
                else:
                    fills.verify(layer, field, fit, legend, check)
            elif classification is not None:
                reload_verified(layer, stage / "style.qml", field, fit, check)
        finally:
            del layer, backdrop
        if filehash(source, check) != report["sha256"] or filehash(boundary, check) != digest:
            raise GeoError("Input changed during rendering")
        report.update(legend=legend, coverage_sha256=digest)
        if proportional:
            (stage / "legend.json").write_text(json.dumps(legend, ensure_ascii=False, indent=2), encoding="utf8")
            report["hashes"] = {p.name: filehash(p, check) for p in stage.iterdir() if p.is_file()}
        if choropleth is None:
            report.update(palette=palette, marker=shape, size_mm=size)
        else:
            stats = {k: info[k] for k in ("minimum", "maximum", "mean", "median",
                                         "population_stddev", "valid", "missing", "invalid")}
            for name, data in (("statistics", stats), ("classification", info), ("legend", legend)):
                (stage / (name + ".json")).write_text(json.dumps(data, ensure_ascii=False,
                                                          allow_nan=False, indent=2), encoding="utf8")
            report["hashes"] = {p.name: filehash(p, check) for p in stage.iterdir() if p.is_file()}
        (stage / "map.json").write_text(json.dumps(report, ensure_ascii=False,
                                                allow_nan=False, indent=2), encoding="utf8")
    return report
