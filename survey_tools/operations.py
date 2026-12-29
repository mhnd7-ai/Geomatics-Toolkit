from .resilience import replace
import csv
from struct import pack
import math
import os
import tempfile
from contextlib import contextmanager
from pathlib import Path

from qgis.PyQt.QtCore import QMetaType
from qgis.core import (
    Qgis, QgsVariantUtils, QgsDistanceArea, QgsFeature, QgsFeatureRequest, QgsField, QgsGeometry, QgsLayoutExporter,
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
        replace(temp, path)
    finally:
        Path(temp).unlink(missing_ok=True)


def write_batch(provider, batch, lines, tr):
    """The provider owns a private, unpublished memory layer until all rows succeed."""
    expected = len(lines)
    ok, added = provider.addFeatures(batch)
    if not ok or len(added) != expected:
        raise ValueError(tr("Unpublished batch, CSV lines", "دفعة لم تُنشر، أسطر الملف") +
                         f" {lines[0]}–{lines[-1]} ({len(added)}/{expected})")
    return expected


def import_points(path, crs, tr, check=lambda: None):
    if not crs.isValid():
        raise ValueError(tr("Choose a valid CRS", "اختر نظام إحداثيات صالحًا"))
    geographic = crs.isGeographic()
    layer = QgsVectorLayer("Point", Path(path).stem, "memory")
    layer.setCrs(crs)
    provider = layer.dataProvider()
    if not layer.isValid() or not provider.addAttributes([QgsField("id", QMetaType.Type.QString)]):
        raise ValueError(tr("Cannot create point fields", "تعذر إنشاء حقول النقاط"))
    layer.updateFields()
    with open(path, encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        headers = next(reader, [])
        if set(headers) != {"id", "x", "y"} or len(headers) != 3:
            raise ValueError(tr("Use the CSV header id,x,y", "استخدم عناوين الأعمدة id,x,y"))
        fields = layer.fields()
        identifier, east, north = map(headers.index, ("id","x","y"))
        batch = []
        lines = []
        written = 0
        for row in reader:
            if not row:
                continue
            check()
            try:
                if len(row)!=3:
                    raise ValueError()
                x, y = float(row[east]), float(row[north])
                if geographic and (abs(y) > 90 or abs(x) > 180):
                    raise ValueError()
                if not row[identifier].strip() or not math.isfinite(x) or not math.isfinite(y):
                    raise ValueError()
            except (ValueError, AttributeError, TypeError):
                raise ValueError(tr("Invalid record at line", "سجل غير صالح في السطر") + f" {reader.line_num}")
            feature = QgsFeature(fields)
            feature.setAttributes([row[identifier]])
            feature.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(x, y)))
            batch.append(feature)
            lines.append(reader.line_num)
            if len(batch) < 1024:
                continue
            written += write_batch(provider, batch, lines, tr)
            batch.clear()
            lines.clear()
        if batch:
            written += write_batch(provider, batch, lines, tr)
    if layer.featureCount() != written:
        raise ValueError(tr("Incomplete point layer", "طبقة النقاط غير مكتملة"))
    if not layer.featureCount():
        raise ValueError(tr("Empty file", "الملف فارغ"))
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


def distance_calculator(layer, tr, context):
    kind = layer.geometryType()
    if kind not in (Qgis.GeometryType.Line, Qgis.GeometryType.Polygon):
        raise ValueError(tr("Choose lines or polygons", "اختر طبقة خطوط أو مضلعات"))
    if not layer.crs().isValid():
        raise ValueError(tr("Missing layer CRS", "نظام إحداثيات الطبقة غير محدد"))
    distance = QgsDistanceArea()
    distance.setSourceCrs(layer.crs(), context)
    distance.setEllipsoid("WGS84")
    return distance, kind == Qgis.GeometryType.Polygon


def measure(layer, tr):
    distance, polygon = distance_calculator(layer, tr, QgsProject.instance().transformContext())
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


def inspection_issues(layer, tr, check=lambda: None):
    return list(iter_issues(layer, tr, check))


def iter_issues(layer, tr, check=lambda: None, *, count_only=False):
    seen = set() if count_only else {}
    if not layer.crs().isValid():
        yield tr("Missing layer CRS", "نظام إحداثيات الطبقة غير محدد")
    for feature in layer.getFeatures(QgsFeatureRequest().setNoAttributes()):
        check()
        geometry = feature.geometry()
        if geometry.isEmpty():
            issue = tr("Empty geometry", "هندسة فارغة")
        elif not geometry.isGeosValid():
            issue = tr("Invalid geometry", "هندسة غير صالحة")
        elif QgsWkbTypes.flatType(geometry.wkbType()) == Qgis.WkbType.Point:
            point = geometry.asPoint()
            key = pack("dd", point.x() or 0., point.y() or 0.)
            if count_only:
                if key in seen:
                    yield None
                else:
                    seen.add(key)
                continue
            if key not in seen:
                seen[key] = feature.id()
                continue
            issue = tr("Same XY as", "تطابق إحداثيات مع") + f" #{seen[key]}"
        else:
            continue
        yield f"#{feature.id()}   {issue}"


def inspect(layer, tr):
    return inspection_issues(layer, tr) or [tr("No issues found in these checks", "لم تظهر أخطاء في الفحوص المنفذة")]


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
