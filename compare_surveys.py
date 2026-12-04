"""Compare two metre-based survey CSVs by point number."""
import argparse
import csv
from decimal import Decimal
import math
from pathlib import Path

from survey_points import read_points


def compare_surveys(reference, observed, report, horizontal, vertical):
    for tolerance in (horizontal, vertical):
        if not math.isfinite(tolerance) or tolerance < 0:
            raise ValueError("Tolerances must be finite and nonnegative (metres)")
    baseline = {p.number: p for p in read_points(reference)}
    latest = {p.number: p for p in read_points(observed)}
    with Path(report).open("x", encoding="utf-8", newline="") as output:
        writer = csv.writer(output)
        writer.writerow(["point_number", "status", "delta_e_m", "delta_n_m", "delta_z_m", "horizontal_m"])
        for number in sorted(baseline.keys() | latest.keys()):
            if number not in baseline or number not in latest:
                status = "new" if number in latest else "missing"
                writer.writerow([number, status, "", "", "", ""])
                continue
            old, new = baseline[number], latest[number]
            # Decimal subtraction keeps inclusive decimal tolerances stable at large eastings.
            de, dn, dz = (float(Decimal(str(b)) - Decimal(str(a))) for a, b in (
                (old.easting, new.easting), (old.northing, new.northing),
                (old.elevation, new.elevation)))
            shift = math.hypot(de, dn)
            status = "review" if shift > horizontal or abs(dz) > vertical else "within"
            writer.writerow([number, status, de, dn, dz, shift])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference")
    parser.add_argument("observed")
    parser.add_argument("report")
    parser.add_argument("--horizontal", required=True, type=float, help="Horizontal tolerance in metres")
    parser.add_argument("--vertical", required=True, type=float, help="Vertical tolerance in metres")
    args = parser.parse_args()
    try:
        compare_surveys(**vars(args))
    except (ValueError, OSError) as exc:
        parser.exit(1, f"Error: {exc}\n")
