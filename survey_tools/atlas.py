"""Indexed polygon atlas with an isolated optional project layout renderer."""

import csv
import math
from pathlib import Path

from qgis.core import (
    Qgis,
    QgsDistanceArea,
    QgsFeatureRequest,
    QgsSpatialIndex,
    QgsCoordinateTransformContext,
    QgsVariantUtils,
    QgsRectangle,
    QgsProcessingAlgorithm,
    QgsProcessingParameterVectorLayer,
    QgsProcessingParameterField,
    QgsProcessing,
    QgsProcessingParameterLayout,
    QgsProcessingParameterNumber,
    QgsProcessingParameterBoolean,
    QgsProcessingParameterString,
    QgsProcessingParameterFolderDestination,
    QgsProcessingException,
    QgsLayoutItemMap,
    QgsLayoutItemLabel,
    QgsLayoutExporter,
    QgsProcessingParameterEnum,
)
from qgis.PyQt.QtCore import QPointF, QRectF, Qt
from .resilience import monitored
from qgis.PyQt.QtGui import QColor, QPen, QPainterPath, QPolygonF

from .excel import workbook
from .pages import pdf, paint, collection, image, text, INK, ACCENT, PAPER
from .service_workflow import label
from .workflow import check_stop, Cancelled


def extent_for(bounds, margin, scale):
    # 180 x 140 mm map frame. Do not crop coverage at a fixed scale.
    resolution = max(bounds.width() / 1800, bounds.height() / 1400) * (
        1 + 2 * margin / 100
    )
    if scale:
        if scale / 10000 < resolution - 1e-10:
            raise ValueError("Scale clips coverage")
        resolution = scale / 10000
    center = bounds.center()
    return QgsRectangle(
        center.x() - 900 * resolution,
        center.y() - 700 * resolution,
        center.x() + 900 * resolution,
        center.y() + 700 * resolution,
    )


def frame(p, bounds, box):
    ratio = min(box.width() / bounds.width(), box.height() / bounds.height())

    def project(point):
        return QPointF(
            box.center().x() + (point.x() - bounds.center().x()) * ratio,
            box.center().y() - (point.y() - bounds.center().y()) * ratio,
        )

    def polygon(geometry, fill, outline):
        path = QPainterPath()
        parts = (
            geometry.asMultiPolygon()
            if geometry.isMultipart()
            else [geometry.asPolygon()]
        )
        for part in parts:
            for ring in part:
                path.addPolygon(QPolygonF([project(v) for v in ring]))
        p.setBrush(QColor(fill))
        p.setPen(QPen(QColor(outline), 4))
        p.drawPath(path)

    return polygon, project


def draw_sheet(p, areas, feature, points, extent, stats, title, number, total, opts):
    ar = opts.get("language") == "ar"
    t = lambda en, arabic: arabic if ar else en
    accent = opts.get("color", ACCENT)
    p.fillRect(0, 0, 2970, 230, QColor(INK))
    text(
        p, 90, 30, 2770, 70, t("SERVICE ATLAS", "أطلس الخدمات"), 38, "#67d6c3", True, ar
    )
    text(p, 90, 100, 2770, 100, title, 64, "white", True, ar)
    box = QRectF(100, 310, 1800, 1400)
    p.fillRect(box, QColor(PAPER))
    poly, project = frame(p, extent, box)
    p.save()
    p.setClipRect(box)
    poly(feature.geometry(), "#cae7df", accent)
    for i, point in enumerate(points, 1):
        loc = project(point.asPoint())
        p.setPen(QPen(Qt.white, 6))
        p.setBrush(QColor("#c6532e"))
        p.drawEllipse(loc, 24, 24)
        if opts.get("labels", True):
            text(p, loc.x() + 28, loc.y() - 63, 135, 65, i, 34, INK, True)
    p.restore()
    text(p, 1750, 334, 120, 100, "↑ N", 36, INK, True)
    length = 10 ** math.floor(math.log10(extent.width() / 3))
    width = round(1800 * length / extent.width())
    p.fillRect(100, 1760, width, 12, QColor(INK))
    text(
        p, 100, 1780, 1000, 70, f"{length:g} m   ·   1:{extent.width() / 0.18:,.0f}", 34
    )
    if opts.get("legend", True):
        text(
            p,
            895,
            1750,
            1005,
            90,
            t("● Service     ▧ Neighborhood", "● خدمة       ▧ حي"),
            41,
            accent,
            True,
            ar,
        )
    if opts.get("overview", True):
        inset = QRectF(2020, 315, 830, 310)
        p.fillRect(inset, QColor(PAPER))
        small, _ = frame(p, areas.extent(), inset.adjusted(30, 30, -30, -30))
        for other in areas.getFeatures():
            small(
                other.geometry(),
                accent if other.id() == feature.id() else "#dce4e8",
                "white",
            )
    names = [
        t("Services", "الخدمات"),
        t("Population", "السكان"),
        t("Area · km²", "المساحة كم²"),
        t("Residents / km²", "نسمة لكل كم²"),
        t("Services / 10,000", "خدمات لكل ١٠ آلاف نسمة"),
    ]
    for i, (name, value) in enumerate(zip(names, stats)):
        y = 680 + i * 224
        text(p, 2020, y, 830, 72, name, 39, INK, False, ar)
        text(
            p,
            2020,
            y + 73,
            830,
            95,
            "—" if value is None else f"{value:,.3f}".rstrip("0").rstrip("."),
            63,
            accent,
            True,
            ar,
        )
    p.fillRect(100, 1900, 2750, 4, QColor(accent))
    text(
        p,
        100,
        1920,
        2100,
        94,
        f"GEOMATICS    /    {areas.crs().authid()}    /    FID {feature.id()}",
        33,
    )
    text(p, 2450, 1920, 400, 94, f"{number} / {total}", 40, INK, True, False)


def render_layout(
    layout,
    areas,
    services,
    feature,
    ids,
    extent,
    title,
    stats,
    number,
    total,
    dpi,
    filtered,
):
    # Desktop only. Clone a one-page layout and explicitly constrain every map.
    copy = layout.clone()
    try:
        if copy.pageCollection().pageCount() != 1:
            raise ValueError("Select a single-page layout")
        area = areas.materialize(QgsFeatureRequest().setFilterFid(feature.id()))
        points = (
            services.materialize(QgsFeatureRequest().setFilterFids(ids))
            if filtered
            else services
        )
        maps = 0
        for item in copy.items():
            if isinstance(item, QgsLayoutItemMap):
                maps += 1
                item.setFollowVisibilityPreset(False)
                item.setAtlasDriven(False)
                item.setCrs(areas.crs())
                item.setLayers([points, area])
                item.setKeepLayerSet(True)
                item.zoomToExtent(extent)
            if isinstance(item, QgsLayoutItemLabel):
                values = dict(
                    zip(("services", "population", "area", "density", "rate"), stats)
                )
                values.update(title=title, page=f"{number} / {total}", fid=feature.id())
                if item.id() in values:
                    value = values[item.id()]
                    item.setText("—" if value is None else str(value))
        if not maps:
            raise ValueError("Layout needs a map")
        rendered = QgsLayoutExporter(copy).renderPageToImage(0, dpi=dpi)
        if rendered.isNull():
            raise ValueError("Layout render failed")
        return rendered
    finally:
        # Unparented clone belongs to this main-thread call. Release it before
        # temporary layers leave scope, even inside a long synchronous atlas.
        from qgis.PyQt import sip

        sip.delete(copy)


def atlas(
    areas,
    services,
    name,
    population,
    destination,
    options,
    check,
    layout=None,
    progress=lambda n: None,
):
    if (
        areas.geometryType() != Qgis.GeometryType.Polygon
        or not areas.crs().isValid()
        or areas.crs().mapUnits() != Qgis.DistanceUnit.Meters
        or services.crs() != areas.crs()
        or services.geometryType() != Qgis.GeometryType.Point
        or not areas.featureCount()
        or name not in areas.fields().names()
        or population not in areas.fields().names()
    ):
        raise ValueError("Use polygons and points on one projected metre grid")
    dpi = options.get("dpi", 150)
    margin = options.get("margin", 10)
    scale = options.get("scale", 0)
    filtered = options.get("filter", True)
    measure = QgsDistanceArea()
    measure.setSourceCrs(areas.crs(), QgsCoordinateTransformContext())
    measure.setEllipsoid("WGS84")
    index = QgsSpatialIndex(flags=QgsSpatialIndex.FlagStoreFeatureGeometries)
    for f in services.getFeatures():
        check()
        if (
            f.geometry().isEmpty()
            or f.geometry().isMultipart()
            or not f.geometry().isGeosValid()
        ):
            raise ValueError("Use valid single service points")
        if not index.addFeature(f):
            raise ValueError("Cannot index service geometry")
    total = areas.featureCount()
    if total <= 0:
        raise ValueError("Empty or unknown feature count")
    fields=[
                "page",
                "fid",
                "name",
                "services",
                "population",
                "area_km2",
                "pop_km2",
                "svc_10k",
                "xmin",
                "ymin",
                "xmax",
                "ymax",
            ]
    with (
        collection(destination, check) as folder,
        workbook(folder/'pages.xlsx',fields,dict(crs=areas.crs().authid()),options.get('language')=='ar') as append,
        pdf(folder / "atlas.pdf", dpi, True) as (writer, painter),
        (folder / "pages.csv").open("w", encoding="utf-8-sig", newline="") as stream,
    ):
        from .geo_credits import credits
        credits(folder,[areas,services],check)
        table = csv.writer(stream)
        table.writerow(fields)
        for number, feature in enumerate(areas.getFeatures(), 1):
            check()
            polygon = feature.geometry()
            if polygon.isEmpty() or not polygon.isGeosValid():
                raise ValueError("Invalid polygon")
            extent = extent_for(polygon.boundingBox(), margin, scale)
            area = measure.measureArea(polygon) / 1e6
            if not math.isfinite(area) or area <= 0:
                raise ValueError("Invalid area")
            nearby = index.intersects(extent)
            ids = []
            for fid in nearby:
                check()
                if polygon.contains(index.geometry(fid)):
                    ids.append(fid)
            selected = [
                index.geometry(fid) for fid in sorted(ids if filtered else nearby)
            ]
            count = len(ids)
            pop = feature[population]
            pop = None if QgsVariantUtils.isNull(pop) else float(pop)
            if pop is not None and (not math.isfinite(pop) or pop < 0):
                raise ValueError("Invalid population")
            stats = [
                count,
                pop,
                area,
                pop / area if pop is not None else None,
                count * 10000 / pop if pop else None,
            ]
            key = (
                feature.id() if QgsVariantUtils.isNull(feature[name]) else feature[name]
            )
            title = f"{options.get('title', '')} {key}".strip()
            record = [
                    number,
                    feature.id(),
                    key,
                    *stats,
                    extent.xMinimum(),
                    extent.yMinimum(),
                    extent.xMaximum(),
                    extent.yMaximum(),
                ]
            table.writerow(record)
            append(record)
            if layout:
                rendered = render_layout(
                    layout,
                    areas,
                    services,
                    feature,
                    ids,
                    extent,
                    title,
                    stats,
                    number,
                    total,
                    dpi,
                    filtered,
                )

                def draw(p):
                    ratio = min(2970 / rendered.width(), 2100 / rendered.height())
                    w, h = rendered.width() * ratio, rendered.height() * ratio
                    p.drawImage(QRectF((2970 - w) / 2, (2100 - h) / 2, w, h), rendered)
            else:

                def draw(p):
                    draw_sheet(
                        p,
                        areas,
                        feature,
                        selected,
                        extent,
                        stats,
                        title,
                        number,
                        total,
                        options,
                    )

            if number > 1 and not writer.newPage():
                raise OSError("Cannot add page")
            paint(painter, draw, 2970, 2100)
            if options.get("individual", True):
                with pdf(folder / f"{number:04}.pdf", dpi, True) as (_, single):
                    paint(single, draw, 2970, 2100)
            if options.get("png", True):
                image(folder / f"{number:04}.png", draw, dpi)
            progress(number / total * 99)
    return {}, {"pages": total}


class AtlasAlgorithm(QgsProcessingAlgorithm):
    def name(self):
        return "atlas"

    def displayName(self):
        return label("Service atlas", "أطلس الخدمات")

    def createInstance(self):
        return AtlasAlgorithm()

    def flags(self):
        return super().flags() | Qgis.ProcessingAlgorithmFlag.NoThreading

    def initAlgorithm(self, config=None):
        add = self.addParameter
        add(
            QgsProcessingParameterVectorLayer(
                "AREAS", label("Coverage", "الأحياء"), [QgsProcessing.TypeVectorPolygon]
            )
        )
        add(
            QgsProcessingParameterVectorLayer(
                "SERVICES",
                label("Services", "الخدمات"),
                [QgsProcessing.TypeVectorPoint],
            )
        )
        for key, en, ar in [
            ("NAME", "Feature name", "الاسم"),
            ("POPULATION", "Population", "السكان"),
        ]:
            add(
                QgsProcessingParameterField(
                    key, label(en, ar), parentLayerParameterName="AREAS"
                )
            )
        add(
            QgsProcessingParameterLayout(
                "LAYOUT",
                label("Optional project layout", "تخطيط اختياري"),
                optional=True,
            )
        )
        add(
            QgsProcessingParameterString(
                "TITLE", label("Title", "العنوان"), optional=True
            )
        )
        add(
            QgsProcessingParameterEnum(
                "LANGUAGE",
                label("Language", "اللغة"),
                ["English", "العربية"],
                defaultValue=0,
            )
        )
        for key, en, ar, value, lo, hi in [
            ("DPI", "Resolution", "الدقة", 150, 72, 600),
            ("MARGIN", "Margin %", "الهامش", 10, 0, 100),
            (
                "SCALE",
                "Scale denominator (0 auto)",
                "مقام المقياس (صفر تلقائي)",
                0,
                0,
                100000000,
            ),
        ]:
            add(
                QgsProcessingParameterNumber(
                    key, label(en, ar), defaultValue=value, minValue=lo, maxValue=hi
                )
            )
        for key, en, ar in [
            ("FILTER", "Filter points", "تصفية النقط"),
            ("LABELS", "Labels", "التسميات"),
            ("LEGEND", "Legend", "المفتاح"),
            ("OVERVIEW", "Overview", "خريطة عامة"),
            ("PNG", "PNG", "صور"),
            ("INDIVIDUAL", "Separate PDFs", "ملفات منفصلة"),
        ]:
            add(QgsProcessingParameterBoolean(key, label(en, ar), defaultValue=True))
        add(
            QgsProcessingParameterFolderDestination(
                "OUTPUT", label("New directory", "مجلد جديد")
            )
        )

    @monitored
    def processAlgorithm(self, parameters, context, feedback):
        def string(key):
            return self.parameterAsString(parameters, key, context)

        options = {
            key.lower(): self.parameterAsBool(parameters, key, context)
            for key in ("FILTER", "LABELS", "LEGEND", "OVERVIEW", "PNG", "INDIVIDUAL")
        }
        options.update(
            {
                key.lower(): self.parameterAsInt(parameters, key, context)
                for key in ("DPI", "SCALE", "MARGIN")
            }
        )
        options.update(
            title=string("TITLE"),
            language="ar"
            if self.parameterAsEnum(parameters, "LANGUAGE", context)
            else "en",
        )
        target = Path(string("OUTPUT"))
        layout = self.parameterAsLayout(parameters, "LAYOUT", context)
        if string("LAYOUT") and layout is None:
            raise QgsProcessingException(label("Missing layout", "التخطيط غير موجود"))
        try:
            if target.exists():
                raise FileExistsError()
            atlas(
                self.parameterAsVectorLayer(parameters, "AREAS", context),
                self.parameterAsVectorLayer(parameters, "SERVICES", context),
                string("NAME"),
                string("POPULATION"),
                target,
                options,
                lambda: check_stop(feedback.isCanceled),
                layout,
                feedback.setProgress,
            )
        except (ValueError, OSError, Cancelled) as exc:
            raise QgsProcessingException(
                label(
                    "Check coverage, metre CRS, layout, scale and new directory",
                    "راجع الأحياء ونظام المتر والتخطيط والمقياس والمجلد الجديد",
                )
            ) from exc
        feedback.setProgress(100)
        return {"OUTPUT": str(target)}
