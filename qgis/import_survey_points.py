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
    QgsProject,
    QgsVectorLayer,
)

from survey_points import read_points


def load_survey_points(csv_path, epsg, project=None):
    """Add a memory PointZ layer. The EPSG code describes the input coordinates."""
    crs = QgsCoordinateReferenceSystem(f"EPSG:{int(epsg)}")
    if (
        not crs.isValid()
        or crs.type() != Qgis.CrsType.Projected
        or crs.mapUnits() != Qgis.DistanceUnit.Meters
    ):
        raise ValueError("Use a projected EPSG coordinate system in metres")

    points = read_points(csv_path)
    layer = QgsVectorLayer("PointZ", Path(csv_path).stem, "memory")
    if not layer.isValid():
        raise RuntimeError("Could not create the QGIS memory layer")
    layer.setCrs(crs)
    provider = layer.dataProvider()
    if not provider.addAttributes([
        QgsField("point_number", QMetaType.Type.Int),
        QgsField("elevation", QMetaType.Type.Double),
        QgsField("description", QMetaType.Type.QString, len=254),
    ]):
        raise RuntimeError("Could not create the survey fields")
    layer.updateFields()

    features = []
    for point in points:
        feature = QgsFeature(layer.fields())
        feature.setGeometry(QgsGeometry(QgsPoint(point.easting, point.northing, point.elevation)))
        feature.setAttributes([point.number, point.elevation, point.description])
        features.append(feature)

    if not provider.addFeatures(features)[0]:
        raise RuntimeError("Could not write points to the QGIS memory layer")
    layer.updateExtents()
    (project if project is not None else QgsProject.instance()).addMapLayer(layer)
    return layer
