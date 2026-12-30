"""A printable atlas for selected polygons and locally loaded service layers."""

import csv
import json
import math
from collections import defaultdict
from pathlib import Path

from qgis.core import (
    Qgis,
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsDistanceArea,
    QgsGeometry,
    QgsProcessing,
    QgsProcessingAlgorithm,
    QgsProcessingException,
    QgsProcessingOutputFile,
    QgsProcessingParameterField,
    QgsProcessingParameterFile,
    QgsProcessingParameterFolderDestination,
    QgsProcessingParameterMultipleLayers,
    QgsProcessingParameterPoint,
    QgsProcessingParameterString,
    QgsProcessingParameterVectorLayer,
    QgsSpatialIndex,
    QgsVariantUtils,
    QgsWkbTypes,
)
from qgis.PyQt.QtCore import QRectF
from qgis.PyQt.QtGui import QColor, QPen, QPolygonF

from .atlas import frame
from .pages import ACCENT, INK, PAPER, collection, paint, pdf, text
from .resilience import monitored
from .service_workflow import check_cancelled, label

COLORS = (
    "#087e83",
    "#ca682b",
    "#6653a2",
    "#2566ab",
    "#ba405f",
    "#57822f",
    "#90512a",
    "#2a839f",
)


def published(path, iso, level, check):
    tables = defaultdict(list)
    if not path:
        return tables
    if len(iso) != 3 or not level:
        raise QgsProcessingException(
            "Specify ISO3 and the administrative level from matrix.csv"
        )
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        keys = (
            "indicator",
            "value",
            "unit",
            "publisher",
            "source_url",
            "observation_year",
            "source_category",
            "validation_status",
        )
        if not {*keys, "iso3", "area", "administrative_level"} <= set(
            reader.fieldnames or []
        ):
            raise QgsProcessingException("Invalid matrix.csv")
        for i, r in enumerate(reader):
            if i % 256 == 0:
                check()
            if r["iso3"] != iso or r["administrative_level"] != level or not r["value"]:
                continue
            if not math.isfinite(float(r["value"])):
                raise QgsProcessingException("Invalid observation")
            tables[r["area"] or iso].append({k: r[k] for k in keys})
    return tables


def draw(p, row, area, shapes, pin, index, count):
    p.fillRect(0, 0, 2970, 305, QColor(INK))
    text(p, 90, 38, 1710, 115, row["area"], 84, "white", True)
    text(
        p,
        92,
        161,
        2480,
        89,
        "GEOMATICS   /   SERVICE ATLAS     ·     أطلس الخدمات",
        39,
        "#a4e3de",
        True,
    )
    text(p, 2560, 72, 385, 110, f"{index:02} / {count:02}", 57, "white", True)
    box = QRectF(80, 380, 1700, 1410)
    p.fillRect(box, QColor(PAPER))
    polygon, project = frame(p, area.boundingBox(), box.adjusted(50, 50, -50, -50))
    polygon(area, "#fffdf5", "#406b7a")
    for group, geom in shapes:
        color = QColor(COLORS[group % len(COLORS)])
        if geom.type() == QgsWkbTypes.PolygonGeometry:
            fill = QColor(color)
            fill.setAlpha(95)
            polygon(geom, fill, color)
        elif geom.type() == QgsWkbTypes.LineGeometry:
            p.setPen(QPen(color, 5))
            for line in (
                geom.asMultiPolyline() if geom.isMultipart() else [geom.asPolyline()]
            ):
                p.drawPolyline(QPolygonF([project(pt) for pt in line]))
        elif geom.type() == QgsWkbTypes.PointGeometry:
            p.setPen(QPen(QColor("white"), 2))
            p.setBrush(color)
            for pt in geom.vertices():
                p.drawEllipse(project(pt), 10, 10)
    if pin is not None:
        p.setBrush(QColor("#ffdb53"))
        p.setPen(QPen(QColor(INK), 6))
        p.drawEllipse(project(pin), 23, 23)
    p.fillRect(1870, 105, 510, 131, QColor(INK))
    text(p, 1880, 87, 550, 78, f"{row['km2']:,.1f} km²", 48, "white", True)
    text(p, 1880, 163, 480, 52, "Area  /  مساحة النطاق", 30, "#a4e3de")
    if pin is not None:
        text(
            p,
            1860,
            1280,
            1030,
            54,
            "●   Selected location  /  الموقع المحدد",
            35,
            INK,
            True,
        )
    text(p, 1860, 365, 1030, 82, "Mapped records  /  سجلات الخريطة", 47, INK, True)
    for i, r in enumerate(row["layers"][:8]):
        y = 480 + 104 * i
        p.fillRect(1860, y + 12, 34, 34, QColor(COLORS[i]))
        text(p, 1925, y, 603, 64, r["layer"], 37, INK, True)
        value = f"{r['km']:,.2f} km" if "km" in r else f"{r['records']:,}"
        text(p, 2530, y, 365, 64, value, 38, ACCENT, True)
    text(p, 1860, 1344, 1020, 76, "Matrix  /  بيانات الجدول المطابقة", 44, INK, True)
    for i, r in enumerate(row["observations"][:3]):
        y = 1435 + 117 * i
        text(
            p,
            1860,
            y,
            1030,
            53,
            f"{r['indicator']}   {r['value']} {r['unit']}",
            32,
            INK,
            True,
        )
        text(
            p,
            1860,
            y + 52,
            1030,
            50,
            f"{r['observation_year'] or '—'}  ·  {r['publisher']}  ·  {r['source_category']}",
            28,
        )
    if not row["observations"]:
        text(p, 1860, 1450, 1030, 72, "No matching data  /  لا توجد بيانات مطابقة", 35)
    text(
        p,
        86,
        1832,
        2780,
        70,
        "Layer intersections per polygon. Boundary points can appear on adjacent sheets. See JSON for all observations.",
        34,
    )
    text(
        p,
        86,
        1908,
        2780,
        74,
        "الأعداد تخص الطبقات المدخلة وقد تتكرر على الحدود المشتركة. لا تعوّض الإحصاءات الرسمية.",
        39,
        INK,
        True,
        True,
    )
    text(
        p,
        88,
        1990,
        2780,
        58,
        "Local azimuthal equidistant  ·  WGS84 lengths  ·  © OpenStreetMap contributors, ODbL where applicable",
        29,
        ACCENT,
    )


class AreaReport(QgsProcessingAlgorithm):
    def name(self):
        return "area_service_report"

    def displayName(self):
        return label(
            "Find area and export service atlas", "تحديد المنطقة وتصدير أطلس الخدمات"
        )

    def group(self):
        return label("Global atlas data", "بيانات الأطلس العالمي")

    def groupId(self):
        return "globalatlas"

    def createInstance(self):
        return AreaReport()

    def flags(self):
        return super().flags() | Qgis.ProcessingAlgorithmFlag.NoThreading

    def shortHelpString(self):
        return label(
            "Choose up to eight service layers. Optional map point selects containing polygons. Use an exact area key, level and ISO3 for matrix.csv. Lines show clipped kilometres. Other layers show intersecting features.",
            "اختر حتى ثماني طبقات. حدد نقطة على الخريطة أو اتركها فارغة لكل المناطق. ربط الجدول يتطلب تطابق مفتاح المنطقة والمستوى ورمز الدولة. الخطوط بالكيلومتر.",
        )

    def initAlgorithm(self, config=None):
        add = self.addParameter
        add(
            QgsProcessingParameterVectorLayer(
                "AREAS", label("Areas", "المناطق"), [QgsProcessing.TypeVectorPolygon]
            )
        )
        add(
            QgsProcessingParameterField(
                "KEY",
                label("Unique area name or code", "اسم أو رمز المنطقة الفريد"),
                parentLayerParameterName="AREAS",
            )
        )
        add(
            QgsProcessingParameterMultipleLayers(
                "LAYERS",
                label("Service layers", "طبقات الخدمات"),
                QgsProcessing.TypeVectorAnyGeometry,
            )
        )
        add(
            QgsProcessingParameterPoint(
                "POINT",
                label(
                    "Pick on map or enter coordinates",
                    "حدد من الخريطة أو أدخل الإحداثيات",
                ),
                optional=True,
            )
        )
        add(
            QgsProcessingParameterFile(
                "MATRIX",
                label("Optional matrix.csv", "جدول المؤشرات الاختياري"),
                extension="csv",
                optional=True,
            )
        )
        for k, en, ar in (
            ("ISO", "Matrix ISO3", "رمز الدولة الثلاثي"),
            ("LEVEL", "Matrix administrative level", "المستوى الإداري في الجدول"),
        ):
            add(QgsProcessingParameterString(k, label(en, ar), optional=True))
        add(
            QgsProcessingParameterFolderDestination(
                "OUTPUT", label("New folder", "مجلد جديد")
            )
        )
        for key in ("PDF", "JSON"):
            self.addOutput(QgsProcessingOutputFile(key, key))

    @monitored
    def processAlgorithm(self, parameters, context, feedback):
        def check():
            check_cancelled(feedback)

        def option(key):
            return self.parameterAsString(parameters, key, context).strip()

        areas = self.parameterAsVectorLayer(parameters, "AREAS", context)
        layers = self.parameterAsLayerList(parameters, "LAYERS", context)
        dest = Path(option("OUTPUT"))
        key = option("KEY")
        if (
            dest.exists()
            or not 1 <= len(layers) <= 8
            or not areas
            or not areas.crs().isValid()
            or key not in areas.fields().names()
        ):
            raise QgsProcessingException("Check destination, layers, CRS and area key")
        iso = option("ISO").upper()
        level = option("LEVEL")
        tables = published(option("MATRIX"), iso, level, check)
        pin = None
        if parameters.get("POINT") not in (None, ""):
            pin = self.parameterAsPoint(parameters, "POINT", context, areas.crs())
            if pin.isEmpty():
                raise QgsProcessingException("Invalid location")
        selected = {}
        for feature in areas.getFeatures():
            check()
            geom = feature.geometry()
            if geom.isEmpty() or not geom.isGeosValid():
                raise QgsProcessingException("Invalid area geometry")
            if pin is not None and not geom.intersects(QgsGeometry.fromPointXY(pin)):
                continue
            name = str(feature[key]).strip()
            if QgsVariantUtils.isNull(feature[key]) or not name or name in selected:
                raise QgsProcessingException("Missing or duplicate area key")
            selected[name] = geom
        if not selected:
            raise QgsProcessingException("No area contains this location")
        if level == "national" and tables and set(selected) != {iso}:
            raise QgsProcessingException("National keys must be ISO3 codes")
        if option("MATRIX") and not set(selected).intersection(tables):
            feedback.pushWarning("No exact matrix matches")
        wgs = QgsCoordinateReferenceSystem("EPSG:4326")
        to_geo = QgsCoordinateTransform(areas.crs(), wgs, context.transformContext())
        prepared = []
        for layer in layers:
            if not layer.crs().isValid():
                raise QgsProcessingException("Missing service CRS")
            ix = QgsSpatialIndex(flags=QgsSpatialIndex.FlagStoreFeatureGeometries)
            transform = QgsCoordinateTransform(
                layer.crs(), areas.crs(), context.transformContext()
            )
            for f in layer.getFeatures():
                check()
                g = f.geometry()
                if g.isEmpty() or not g.isGeosValid():
                    raise QgsProcessingException("Invalid geometry in " + layer.name())
                g.transform(transform)
                f.setGeometry(g)
                if not ix.addFeature(f):
                    raise QgsProcessingException("Index failed")
            prepared.append((layer, ix))
        measure = QgsDistanceArea()
        measure.setSourceCrs(areas.crs(), context.transformContext())
        measure.setEllipsoid("WGS84")
        if not measure.willUseEllipsoid():
            raise QgsProcessingException("Ellipsoidal measurement unavailable")
        report = {
            "iso3": iso,
            "level": level,
            "areas": [],
            "scope": "Intersections within each area. Never sum across shared boundaries.",
        }
        with collection(dest, check) as stage:
            with pdf(stage / "atlas.pdf", landscape=True) as (writer, p):
                for num, (name, area) in enumerate(sorted(selected.items()), 1):
                    check()
                    center = to_geo.transform(area.pointOnSurface().asPoint())
                    crs = QgsCoordinateReferenceSystem()
                    if not crs.createFromProj(
                        f"+proj=aeqd +lat_0={center.y()} +lon_0={center.x()} +datum=WGS84 +units=m +no_defs"
                    ):
                        raise QgsProcessingException("Projection unavailable")
                    tr = QgsCoordinateTransform(
                        areas.crs(), crs, context.transformContext()
                    )
                    row = {
                        "area": name,
                        "km2": round(measure.measureArea(area) / 1e6, 6),
                        "layers": [],
                        "observations": tables.get(name, []),
                    }
                    shapes = []
                    for j, (layer, ix) in enumerate(prepared):
                        line = layer.geometryType() == QgsWkbTypes.LineGeometry
                        result = {"layer": layer.name(), "records": 0}
                        length = 0.0
                        for fid in sorted(ix.intersects(area.boundingBox())):
                            check()
                            g = ix.geometry(fid)
                            if not area.intersects(g):
                                continue
                            clipped = area.intersection(g)
                            if clipped.lastError():
                                raise QgsProcessingException(clipped.lastError())
                            if (
                                clipped.isEmpty()
                                or clipped.type() != layer.geometryType()
                            ):
                                continue
                            if line:
                                length += measure.measureLength(clipped)
                            clipped.transform(tr)
                            shapes.append((j, clipped))
                            result["records"] += 1
                        if line:
                            result["km"] = round(length / 1000, 6)
                        row["layers"].append(result)
                    report["areas"].append(row)
                    if num > 1 and not writer.newPage():
                        raise QgsProcessingException("Cannot write new page")
                    projected = QgsGeometry(area)
                    projected.transform(tr)
                    mark = tr.transform(pin) if pin is not None else None
                    paint(
                        p,
                        lambda painter, row=row, projected=projected, shapes=shapes, mark=mark, num=num: (
                            draw(
                                painter,
                                row,
                                projected,
                                shapes,
                                mark,
                                num,
                                len(selected),
                            )
                        ),
                        2970,
                        2100,
                    )
                    feedback.setProgress(num * 100 / len(selected))
            (stage / "report.json").write_text(
                json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2),
                encoding="utf8",
            )
        return {
            "OUTPUT": str(dest),
            "PDF": str(dest / "atlas.pdf"),
            "JSON": str(dest / "report.json"),
        }
