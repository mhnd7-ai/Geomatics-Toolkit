"""Planar field-survey operations on selected features, or the whole layer."""
import math

from qgis.PyQt.QtCore import QMetaType
from qgis.PyQt.QtWidgets import QInputDialog
from qgis.core import Qgis, QgsGeometry, QgsPointXY, QgsWkbTypes

from .survey_dialogs import add_feature, output_layer, publish


# Labels, input instructions and output schemas in menu order.
TOOLS = [
    (("Station points along lines", "توزيع محطات على خط"),
     ("Create points at a fixed interval including both ends.", "أنشئ نقاطًا بفاصل ثابت مع تضمين البداية والنهاية."),
     "Point", ("chain_m",)),
    (("Segment distances and azimuths", "أطوال الأضلاع وسموتها"),
     ("Measure each straight segment from grid north.", "احسب طول كل ضلع وسمته من الشمال الشبكي."),
     "LineString", ("length_m", "azimuth_deg")),
    (("Parcel corner schedule", "جدول إحداثيات أركان القطع"),
     ("Number the vertices of each polygon ring.", "رقّم أركان كل حلقة في المضلع واستخرج إحداثياتها."),
     "Point", ("easting", "northing")),
    (("Stake out by azimuth and distance", "توقيع نقطة بالسمت والمسافة"),
     ("Create a target from each input point.", "أنشئ نقطة توقيع من كل نقطة بداية."),
     "Point", ("azimuth_deg", "distance_m", "easting", "northing")),
    (("Locate a point along a line", "حساب المحطة وبُعد النقطة عن المحور"),
     ("Find the nearest position on each input line part.", "حدّد أقرب موضع على كل جزء من المحور إلى إحداثيات نقطة معلومة."),
     "Point", ("chain_m", "offset_m", "easting", "northing")),
    (("Segment grades from 3D lines", "ميول أضلاع الخطوط ثلاثية الأبعاد"),
     ("Compute signed grades from vertex Z values in metres.", "احسب الميل الموقّع من مناسيب الرؤوس بالمتر."),
     "LineString", ("start_z", "end_z", "run_m", "rise_m", "grade_pct")),
]


def numeric_inputs(parent, tool):
    t = parent.t
    fields_by_tool = {
        0: [(t("Interval (m)", "الفاصل (م)"), 10, .000001, 1e9)],
        3: [(t("Grid azimuth (°)", "السمت الشبكي (°)"), 0, 0, 359.999999),
            (t("Horizontal distance (m)", "المسافة الأفقية (م)"), 10, .000001, 1e9)],
        4: [(t("Point easting (m)", "شرقيات النقطة (م)"), 0, -1e9, 1e9),
            (t("Point northing (m)", "شماليات النقطة (م)"), 0, -1e9, 1e9)],
    }
    values = []
    for label, default, minimum, maximum in fields_by_tool.get(tool, []):
        value, ok = QInputDialog.getDouble(parent, parent.task.currentText(), label,
                                            default, minimum, maximum, 6)
        if not ok:
            return None
        values.append(value)
    return values


def stations(line, interval):
    # Walk each segment once, even for a long alignment with many stations.
    if not math.isfinite(interval) or interval <= 0:
        raise ValueError("Station interval must be finite and positive.")
    travelled = 0.0
    station = 1
    yield line[0], 0.0
    for a, b in zip(line, line[1:]):
        length = a.distance(b)
        end = travelled + length
        if not math.isfinite(end):
            raise ValueError("Line length must be finite.")
        # Treat a grid station within one rounding step of a vertex as that vertex.
        while station * interval < math.nextafter(end, -math.inf):
            chain = station * interval
            ratio = max(0.0, chain - travelled) / length
            yield QgsPointXY(a.x() + ratio * (b.x() - a.x()), a.y() + ratio * (b.y() - a.y())), chain
            station += 1
        travelled = end
    if travelled > 0:
        yield line[-1], travelled


def line_rows(tool, part, values, t):
    vertices = list(part.vertices())
    line = [QgsPointXY(p) for p in vertices]
    if len(line) < 2 or not any(p != line[0] for p in line[1:]):
        raise ValueError(t("Line has zero horizontal length.", "الطول الأفقي للخط يساوي صفرًا."))
    if tool == 0:
        for p, chain in stations(line, values[0]):
            yield QgsGeometry.fromPointXY(p), (chain,)
    elif tool == 4:
        geometry = QgsGeometry.fromPolylineXY(line)
        query = QgsGeometry.fromPointXY(QgsPointXY(*values))
        nearest = geometry.nearestPoint(query)
        p = nearest.asPoint()
        yield nearest, (geometry.lineLocatePoint(nearest), nearest.distance(query), p.x(), p.y())
    else:
        for a, b in zip(vertices, vertices[1:]):
            dx, dy = b.x() - a.x(), b.y() - a.y()
            length = math.hypot(dx, dy)
            if length == 0:
                raise ValueError(t("Adjacent vertices have identical XY.", "يوجد رأسان متتاليان لهما نفس الإحداثيات الأفقية."))
            segment = QgsGeometry.fromPolylineXY([QgsPointXY(a), QgsPointXY(b)])
            if tool == 1:
                yield segment, (length, math.degrees(math.atan2(dx, dy)) % 360)
            else:
                if not all(math.isfinite(z) for z in (a.z(), b.z())):
                    raise ValueError(t("Every vertex needs a finite Z in metres.", "كل رأس يحتاج إلى منسوب صالح بالمتر."))
                rise = b.z() - a.z()
                yield segment, (a.z(), b.z(), length, rise, 100 * rise / length)


def field_layer(tool, source, values, t):
    expected = {2: Qgis.GeometryType.Polygon, 3: Qgis.GeometryType.Point}.get(tool, Qgis.GeometryType.Line)
    if source.geometryType() != expected:
        kind = {Qgis.GeometryType.Line: t("lines", "خطوط"), Qgis.GeometryType.Point: t("points", "نقاط"),
                Qgis.GeometryType.Polygon: t("polygons", "مضلعات")}[expected]
        raise ValueError(t("Required layer", "نوع الطبقة المطلوب") + ": " + kind)
    name, _, output_type, columns = TOOLS[tool]
    fields = [("source_fid", QMetaType.Type.LongLong), ("part_no", QMetaType.Type.Int),
              ("ring_no", QMetaType.Type.Int), ("item_no", QMetaType.Type.Int)]
    target = output_layer(output_type, t(*name), source.crs(),
                          fields + [(key, QMetaType.Type.Double) for key in columns], t)
    features = source.getSelectedFeatures() if source.selectedFeatureCount() else source.getFeatures()
    for feature in features:
        geom = feature.geometry()
        if geom.isEmpty() or QgsWkbTypes.isCurvedType(geom.wkbType()):
            raise ValueError(t("Empty or curved geometry", "هندسة فارغة أو منحنية") + f" #{feature.id()}")
        if tool == 2 and not geom.isGeosValid():
            raise ValueError(t("Invalid parcel geometry", "حدود القطعة غير صالحة") + f" #{feature.id()}")
        for part_no, part in enumerate(geom.constParts(), 1):
            prefix = (feature.id(), part_no)
            if tool == 2:
                polygon = QgsGeometry(part.clone()).asPolygon()
                for ring_no, ring in enumerate(polygon, 1):
                    for corner, p in enumerate(ring[:-1], 1):
                        add_feature(target, QgsGeometry.fromPointXY(p), (*prefix, ring_no, corner, p.x(), p.y()))
            elif tool == 3:
                azimuth, distance = values
                angle = math.radians(azimuth)
                p = QgsPointXY(part.x() + distance * math.sin(angle), part.y() + distance * math.cos(angle))
                add_feature(target, QgsGeometry.fromPointXY(p), (*prefix, None, 1, azimuth, distance, p.x(), p.y()))
            else:
                for i, (geometry, attributes) in enumerate(line_rows(tool, part, values, t), 1):
                    add_feature(target, geometry, (*prefix, None, i, *attributes))
    if not target.featureCount():
        raise ValueError(t("No output features.", "لا توجد معالم ناتجة."))
    return target


def run_field_tool(parent, tool, source):
    values = numeric_inputs(parent, tool)
    if values is None:
        return
    layer = field_layer(tool, source, values, parent.t)
    publish(layer)
    return [parent.t("Output features", "عدد المعالم الناتجة") + f": {layer.featureCount()}"]
