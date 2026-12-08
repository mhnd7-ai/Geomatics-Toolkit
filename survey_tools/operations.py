import csv
import math
import os
import tempfile
from contextlib import contextmanager
from pathlib import Path

from qgis.PyQt.QtCore import QMetaType
from qgis.core import (
    Qgis, QgsVariantUtils, QgsDistanceArea, QgsFeature, QgsField, QgsGeometry, QgsLayoutExporter,
    QgsLayoutItemMap, QgsLayoutPoint, QgsLayoutSize, QgsPointXY, QgsPrintLayout,
    QgsProject, QgsVectorLayer, QgsWkbTypes,
)


@contextmanager
def output_file(destination):
    path = Path(destination)
    fd, temp = tempfile.mkstemp(dir=path.parent, suffix=path.suffix)
    os.close(fd)
    try:
        yield temp
        os.replace(temp, path)
    finally:
        Path(temp).unlink(missing_ok=True)


def import_points(path, crs, tr):
    layer = QgsVectorLayer("Point", Path(path).stem, "memory")
    layer.setCrs(crs)
    provider = layer.dataProvider()
    provider.addAttributes([QgsField("id", QMetaType.Type.QString)])
    layer.updateFields()
    geographic = crs.isGeographic()
    features = []
    with open(path, encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        headers = reader.fieldnames or []
        if set(headers) != {"id", "x", "y"} or len(headers) != 3:
            raise ValueError(tr("Use the CSV header id,x,y", "استخدم عناوين الأعمدة id,x,y"))
        for row in reader:
            try:
                x, y = float(row["x"]), float(row["y"])
                if None in row or not row["id"].strip() or not all(map(math.isfinite, (x, y))):
                    raise ValueError()
            except (ValueError, AttributeError, TypeError):
                raise ValueError(tr("Invalid record at line", "سجل غير صالح في السطر") + f" {reader.line_num}")
            if geographic and abs(y) > 90:
                raise ValueError(tr("Latitude must be between -90 and 90 at line",
                                    "يجب أن يكون خط العرض بين -90 و90 في السطر") + f" {reader.line_num}")
            feature = QgsFeature(layer.fields())
            feature.setAttributes([row["id"]])
            feature.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(x, y)))
            features.append(feature)
    if not features:
        raise ValueError(tr("Empty file", "الملف فارغ"))
    # One provider call for the whole file; adding point by point is far slower on large files.
    if not provider.addFeatures(features)[0]:
        raise ValueError(tr("Cannot add point", "تعذرت إضافة النقطة"))
    layer.updateExtents()
    return layer


def export_points(layer, path, tr):
    if QgsWkbTypes.flatType(layer.wkbType()) != Qgis.WkbType.Point:
        raise ValueError(tr("Choose a single-point layer", "اختر طبقة من نوع نقطة مفردة"))
    with output_file(path) as temp, open(temp, "w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["id", "x", "y"])
        id_index = layer.fields().indexFromName("id")
        for feature in layer.getFeatures():
            geom = feature.geometry()
            if geom.isEmpty():
                raise ValueError(tr("Empty geometry", "هندسة فارغة") + f" #{feature.id()}")
            point = geom.asPoint()
            identifier = feature[id_index] if id_index >= 0 else None
            if QgsVariantUtils.isNull(identifier):
                identifier = feature.id()
            writer.writerow([identifier, point.x(), point.y()])


def measure(layer, tr):
    kind = layer.geometryType()
    if kind not in (Qgis.GeometryType.Line, Qgis.GeometryType.Polygon):
        raise ValueError(tr("Choose lines or polygons", "اختر طبقة خطوط أو مضلعات"))
    if not layer.crs().isValid():
        raise ValueError(tr("Missing layer CRS", "نظام إحداثيات الطبقة غير محدد"))
    distance = QgsDistanceArea()
    distance.setSourceCrs(layer.crs(), QgsProject.instance().transformContext())
    distance.setEllipsoid("WGS84")
    polygon = kind == Qgis.GeometryType.Polygon
    rows = []
    total = 0.0
    for feature in layer.getFeatures():
        geometry = feature.geometry()
        if geometry.isEmpty() or not geometry.isGeosValid():
            raise ValueError(tr("Invalid geometry", "هندسة غير صالحة") + f" #{feature.id()}")
        value = distance.measureArea(geometry) if polygon else distance.measureLength(geometry)
        rows.append(f"#{feature.id()}   {value:,.3f}")
        total += value
    unit = "m²" if polygon else "m"
    return [tr("Total", "الإجمالي") + f"   {total:,.3f} {unit} (WGS84)", *rows]


def inspect(layer, tr):
    issues = []
    seen = {}
    if not layer.crs().isValid():
        issues.append(tr("Missing layer CRS", "نظام إحداثيات الطبقة غير محدد"))
    for feature in layer.getFeatures():
        geometry = feature.geometry()
        if geometry.isEmpty():
            issue = tr("Empty geometry", "هندسة فارغة")
        elif not geometry.isGeosValid():
            issue = tr("Invalid geometry", "هندسة غير صالحة")
        elif QgsWkbTypes.flatType(geometry.wkbType()) == Qgis.WkbType.Point:
            point = geometry.asPoint()
            key = (point.x(), point.y())
            if key not in seen:
                seen[key] = feature.id()
                continue
            issue = tr("Same XY as", "تطابق إحداثيات مع") + f" #{seen[key]}"
        else:
            continue
        issues.append(f"#{feature.id()}   {issue}")
    return issues or [tr("No issues found in these checks", "لم تظهر أخطاء في الفحوص المنفذة")]


def export_pdf(canvas, path, tr):
    layout = QgsPrintLayout(QgsProject.instance())
    layout.initializeDefaults()
    item = QgsLayoutItemMap(layout)
    layout.addLayoutItem(item)
    item.attemptMove(QgsLayoutPoint(10, 10))
    page = layout.pageCollection().pages()[0].pageSize()
    item.attemptResize(QgsLayoutSize(page.width() - 20, page.height() - 20))
    item.setCrs(canvas.mapSettings().destinationCrs())
    item.setLayers(canvas.layers())
    item.setKeepLayerSet(True)
    item.zoomToExtent(canvas.extent())
    item.setMapRotation(canvas.rotation())
    exporter = QgsLayoutExporter(layout)
    with output_file(path) as temp:
        if exporter.exportToPdf(temp, QgsLayoutExporter.PdfExportSettings()) != QgsLayoutExporter.Success:
            raise ValueError(tr("PDF export failed", "تعذر تصدير ملف PDF"))
