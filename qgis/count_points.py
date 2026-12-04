"""Run in the QGIS Python console. Count point features per polygon."""
import processing

def count_points(polygons, points):
    if polygons.crs() != points.crs():
        raise ValueError("Reproject layers to the same CRS first")
    return processing.run("native:countpointsinpolygon", {
        "POLYGONS": polygons, "POINTS": points,
        "FIELD": "point_count", "OUTPUT": "memory:"
    })["OUTPUT"]
