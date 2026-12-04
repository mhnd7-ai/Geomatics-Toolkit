"""Import survey CSV points as 3D features into an ArcGIS Pro file geodatabase."""

import argparse
import logging
from pathlib import Path
import sys

import arcpy

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from survey_points import read_points


def import_survey_points(csv_path, geodatabase, name, epsg):
    """Create a new PointZ feature class using the projected input EPSG code."""
    points = read_points(csv_path)
    gdb = Path(geodatabase).resolve()
    if gdb.suffix.lower() != ".gdb" or not arcpy.Exists(str(gdb)):
        raise ValueError("Choose an existing file geodatabase (.gdb)")
    if not name or arcpy.ValidateTableName(name, str(gdb)) != name:
        raise ValueError("Enter a valid geodatabase feature class name")

    reference = arcpy.SpatialReference(int(epsg))
    if reference.type != "Projected" or reference.metersPerUnit != 1:
        raise ValueError("Use a projected EPSG coordinate system in metres")
    destination = str(gdb / name)
    with arcpy.EnvManager(overwriteOutput=False, outputCoordinateSystem=reference):
        if arcpy.Exists(destination):
            raise FileExistsError(destination)
        output = arcpy.management.CreateFeatureclass(
            str(gdb), name, "POINT", has_z="ENABLED", spatial_reference=reference
        ).getOutput(0)
        try:
            arcpy.management.AddField(output, "point_number", "LONG")
            arcpy.management.AddField(output, "elevation", "DOUBLE")
            arcpy.management.AddField(output, "description", "TEXT", field_length=254)
            fields = ["SHAPE@XYZ", "point_number", "elevation", "description"]
            with arcpy.da.InsertCursor(output, fields) as cursor:
                for point in points:
                    xyz = (point.easting, point.northing, point.elevation)
                    cursor.insertRow((xyz, point.number, point.elevation, point.description))
        except Exception:
            try:
                arcpy.management.Delete(output)
            except Exception:
                logging.exception("Could not remove the incomplete feature class %s", output)
            raise
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", help="Input survey CSV")
    parser.add_argument("geodatabase", help="Existing file geodatabase")
    parser.add_argument("name", help="New feature class name")
    parser.add_argument("--epsg", required=True, type=int, help="Projected input EPSG code")
    args = parser.parse_args()
    try:
        output = import_survey_points(args.source, args.geodatabase, args.name, args.epsg)
    except (ValueError, OSError, RuntimeError, arcpy.ExecuteError) as exc:
        parser.exit(1, f"Error: {exc}\n")
    print(output)


if __name__ == "__main__":
    main()
