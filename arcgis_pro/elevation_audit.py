"""Write a CSV comparison of PointZ geometry and a numeric elevation attribute."""
import csv
from decimal import Decimal
from math import isfinite
from pathlib import Path


def write_elevation_report(rows, destination, tolerance):
    if not isfinite(tolerance) or tolerance < 0:
        raise ValueError("Enter a finite, nonnegative vertical tolerance.")
    limit = Decimal(str(tolerance))
    path = Path(destination)
    if path.suffix.lower() != ".csv":
        raise ValueError("Choose a new .csv report.")
    stream = path.open("x", encoding="utf-8-sig", newline="")
    counts = {"within": 0, "review": 0, "missing": 0}
    try:
        with stream:
            writer = csv.writer(stream)
            writer.writerow(["object_id", "geometry_z", "attribute_z", "geometry_minus_attribute", "status"])
            for oid, geometry_z, recorded in rows:
                values = [v if v is not None and isfinite(v) else None for v in (geometry_z, recorded)]
                delta = None
                status = "missing"
                if None not in values:
                    delta = Decimal(str(values[0])) - Decimal(str(values[1]))
                    status = "review" if abs(delta) > limit else "within"
                writer.writerow([oid, *values, delta, status])
                counts[status] += 1
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    return counts
