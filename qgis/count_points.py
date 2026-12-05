"""Run in the QGIS Python console. Count point features per polygon."""
import processing

def count_points(polygons, points):
    if not polygons.crs().isValid() or not points.crs().isValid():
        raise ValueError("Both layers must have a defined CRS")
    if polygons.crs() != points.crs():
        raise ValueError("Reproject layers to the same CRS first")
    return processing.run("native:countpointsinpolygon", {
        "POLYGONS": polygons, "POINTS": points,
        "FIELD": "point_count", "OUTPUT": "memory:"
    })["OUTPUT"]
