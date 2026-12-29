"""Load validated 3D survey points as a QGIS layer from the Python console."""

from pathlib import Path

from qgis.PyQt.QtCore import QMetaType
from qgis.core import (
    Qgis,
    QgsCoordinateReferenceSystem,
    QgsFeature,
    QgsField,
    QgsGeometry,
    QgsPoint,
    QgsVectorLayer,
)

from .survey_records import iter_points


def insert(provider, features, total):
    expected = len(features)
    ok, added = provider.addFeatures(features)
    if not ok or len(added) != expected:
        raise RuntimeError(f"Unpublished PointZ records {total-expected+1}–{total} ({len(added)}/{expected})")


def survey_layer(csv_path, epsg, check=lambda: None, *, preserve_text=False):
    """Add a memory PointZ layer. The EPSG code describes the input coordinates."""
    crs = QgsCoordinateReferenceSystem(f"EPSG:{int(epsg)}")
    if (
        not crs.isValid()
        or crs.type() != Qgis.CrsType.Projected
        or crs.mapUnits() != Qgis.DistanceUnit.Meters
    ):
        raise ValueError("Use a projected EPSG coordinate system in metres")

    points = iter_points(csv_path, check=check, preserve_text=preserve_text)
    layer = QgsVectorLayer("PointZ", Path(csv_path).stem, "memory")
    if not layer.isValid():
        raise RuntimeError("Could not create the QGIS memory layer")
    layer.setCrs(crs)
    provider = layer.dataProvider()
    if not provider.addAttributes(
        [
            QgsField("point_number", QMetaType.Type.QString if preserve_text else QMetaType.Type.Int),
            QgsField("elevation", QMetaType.Type.Double),
            QgsField("description", QMetaType.Type.QString, len=254),
        ]
    ):
        raise RuntimeError("Could not create the survey fields")
    layer.updateFields()

    features = []
    total = 0
    for point in points:
        check()
        feature = QgsFeature(layer.fields())
        feature.setGeometry(
            QgsGeometry(QgsPoint(point.easting, point.northing, point.elevation))
        )
        feature.setAttributes([point.number, point.elevation, point.description])
        features.append(feature)
        total += 1

        if len(features) == 2048:
            insert(provider, features, total)
            features.clear()
    if features:
        insert(provider, features, total)
    if layer.featureCount() != total:
        raise RuntimeError("Incomplete PointZ layer")
    layer.updateExtents()
    return layer
