"""ArcGIS Pro geoprocessing tools for field survey points."""
import os
import sys

import arcpy

toolkit_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if toolkit_root not in sys.path:
    sys.path.insert(0, toolkit_root)
from arcgis_pro.elevation_audit import write_elevation_report
from arcgis_pro.import_survey_points import import_survey_points


class Toolbox:
    def __init__(self):
        self.label = "Geomatics Toolkit"
        self.alias = "geomaticstoolkit"
        self.tools = [AuditPointElevations, ImportSurveyCSV]


def parameter(label, name, datatype, direction="Input", kind="Required"):
    return arcpy.Parameter(displayName=label, name=name, datatype=datatype,
                           parameterType=kind, direction=direction)


class AuditPointElevations:
    def __init__(self):
        self.label = "Audit point elevations"
        self.description = "Compare PointZ geometry with a numeric elevation attribute in the same vertical units and datum."

    def getParameterInfo(self):
        layer = parameter("Survey points", "points", "GPFeatureLayer")
        layer.filter.list = ["Point"]
        field = parameter("Recorded elevation field", "elevation_field", "Field")
        field.parameterDependencies = [layer.name]
        field.filter.list = ["Short", "Long", "Single", "Double", "BigInteger"]
        tolerance = parameter("Vertical tolerance (input Z units)", "tolerance", "GPDouble")
        tolerance.value = 0.02
        report = parameter("New report (.csv)", "report", "DEFile", "Output")
        report.filter.list = ["csv"]
        return [layer, field, tolerance, report]

    def execute(self, parameters, messages):
        layer = parameters[0].value
        field, tolerance, destination = [p.valueAsText for p in parameters[1:]]
        desc = arcpy.Describe(layer)
        if desc.shapeType != "Point" or not desc.hasZ:
            raise ValueError("Choose a Z-enabled point layer.")
        with arcpy.da.SearchCursor(layer, ["OID@", "SHAPE@", field]) as cursor:
            rows = ((oid, geom.firstPoint.Z if geom and geom.firstPoint else None, recorded)
                    for oid, geom, recorded in cursor)
            counts = write_elevation_report(rows, destination, float(tolerance))
        messages.addMessage("Within tolerance: {within}; review: {review}; missing: {missing}".format(**counts))


class ImportSurveyCSV:
    def __init__(self):
        self.label = "Import survey CSV as 3D points"
        self.description = "Import point_number, easting, northing, elevation and optional description into a file geodatabase."

    def getParameterInfo(self):
        source = parameter("Survey CSV", "source_csv", "DEFile")
        source.filter.list = ["csv"]
        workspace = parameter("Existing file geodatabase", "gdb", "DEWorkspace")
        workspace.filter.list = ["Local Database"]
        name = parameter("New feature class name", "feature_name", "GPString")
        name.value = "survey_points"
        epsg = parameter("Projected input EPSG (metres)", "epsg", "GPLong")
        output = parameter("Imported features", "output_features", "DEFeatureClass", "Output", "Derived")
        return [source, workspace, name, epsg, output]

    def execute(self, parameters, messages):
        source, gdb, name, epsg = [p.valueAsText for p in parameters[:4]]
        output = import_survey_points(source, gdb, name, int(epsg))
        parameters[4].value = output
        messages.addMessage("Created " + output)
