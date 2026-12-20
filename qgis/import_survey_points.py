"""Load validated 3D survey points from the QGIS console."""
from qgis.core import QgsProject

from survey_tools.point_import import survey_layer


def load_survey_points(csv_path, epsg, project=None):
    layer = survey_layer(csv_path, epsg)
    (project if project is not None else QgsProject.instance()).addMapLayer(layer)
    return layer
