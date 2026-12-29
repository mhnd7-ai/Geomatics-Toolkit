"""Neighborhood service counts and population indicators."""
import math

import processing
from qgis.PyQt.QtCore import QMetaType
from qgis.core import (
    NULL, Qgis, QgsDistanceArea, QgsFeatureRequest, QgsField, QgsProject, edit,
)

COMMUNITY = {
    "services": ("Service distribution by neighborhood", "توزيع الخدمات حسب الحي"),
    "indicators": ("Population and service indicators", "مؤشرات السكان والخدمات"),
}
ACTIONS = [COMMUNITY["services"], COMMUNITY["indicators"]]


def check_neighborhoods(layer, t):
    if layer.geometryType() != Qgis.GeometryType.Polygon or not layer.crs().isValid():
        raise ValueError(t("Choose polygons with a defined CRS.", "اختر طبقة أحياء مضلعة بنظام إحداثيات محدد."))


def check_new_fields(layer, names, t):
    for name in names:
        if layer.fields().lookupField(name) >= 0:
            raise ValueError(t("Output field already exists: ", "حقل النتيجة موجود بالفعل: ") + name)


def count_services(layer, points, t, run=processing.run):
    check_neighborhoods(layer, t)
    if points is None or points.geometryType() != Qgis.GeometryType.Point or not points.crs().isValid():
        raise ValueError(t("Choose service points with a defined CRS.", "اختر نقاط الخدمات بنظام إحداثيات محدد."))
    check_new_fields(layer, ["service_count"], t)
    result = run("native:countpointsinpolygon", {
        "POLYGONS": layer, "POINTS": points, "FIELD": "service_count", "OUTPUT": "memory:"
    })["OUTPUT"]
    result.setName(layer.name() + " — " + t("Service counts", "عدد الخدمات"))
    return result


def indicators(layer, population, count, t, context=None, check=lambda: None):
    check_neighborhoods(layer, t)
    names = ["area_km2", "pop_km2", "svc_10k"]
    check_new_fields(layer, names, t)
    for field in (population, count):
        index = layer.fields().indexFromName(field)
        if index < 0 or not layer.fields()[index].isNumeric():
            raise ValueError(t("Choose numeric population and count fields.", "اختر حقلين رقميين للسكان وعدد الخدمات."))
    if population == count:
        raise ValueError(t("Choose two different fields.", "اختر حقلين مختلفين."))
    measure = QgsDistanceArea()
    measure.setSourceCrs(layer.crs(), context if context is not None else QgsProject.instance().transformContext())
    measure.setEllipsoid("WGS84")
    result = layer.materialize(QgsFeatureRequest())
    result.setName(layer.name() + " — " + t("Indicators", "المؤشرات"))
    with edit(result):
        for name in names:
            if not result.addAttribute(QgsField(name, QMetaType.Type.Double)):
                raise RuntimeError(name)
        for feature in result.getFeatures():
            check()
            geom = feature.geometry()
            if geom.isEmpty() or not geom.isGeosValid():
                raise ValueError(t("Invalid neighborhood geometry", "حدود الحي غير صالحة") + f" (FID {feature.id()})")
            area = measure.measureArea(geom) / 1_000_000
            if not math.isfinite(area) or area <= 0:
                raise ValueError(t("Invalid neighborhood area", "مساحة الحي غير صالحة") + f" (FID {feature.id()})")
            pop, services = feature[population], feature[count]
            for value in (pop, services):
                if value != NULL and (not math.isfinite(value) or value < 0):
                    raise ValueError(t("Invalid negative or non-finite value", "قيمة سالبة أو غير منتهية") + f" (FID {feature.id()})")
            if services != NULL and services % 1:
                raise ValueError(t("Service counts must be integers", "عدد الخدمات لازم يكون عددًا صحيحًا") +
                                 f" (FID {feature.id()})")
            values = (area, pop / area if pop != NULL else NULL,
                      services * 10000 / pop if services != NULL and pop != NULL and pop > 0 else NULL)
            for name, value in zip(names, values):
                if not result.changeAttributeValue(feature.id(), result.fields().indexFromName(name), value):
                    raise RuntimeError(name)
    return result
