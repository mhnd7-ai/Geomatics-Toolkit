"""Compare observations by point number on a common metre grid."""
from decimal import Decimal
import csv
import math

from .survey_records import iter_points


def compare_points(reference, observed, horizontal, vertical, *, check=None):
    for tolerance in (horizontal, vertical):
        if not math.isfinite(tolerance) or tolerance < 0:
            raise ValueError("Tolerances must be finite and nonnegative (metres)")
    horizontal_limit = Decimal(str(horizontal))
    vertical_limit = Decimal(str(vertical))
    baseline = {p.number: p for p in iter_points(reference, check=check)}
    latest = {p.number: p for p in iter_points(observed, check=check)}
    for number in sorted(baseline.keys() | latest.keys()):
        if check:
            check()
        old, new = baseline.pop(number, None), latest.pop(number, None)
        if old is None or new is None:
            status = "new" if new is not None else "missing"
            yield new or old, status, (None,) * 4
            continue
        # Decimal subtraction keeps inclusive decimal tolerances stable at large eastings.
        de, dn, dz = (Decimal(str(b)) - Decimal(str(a)) for a, b in (
            (old.easting, new.easting), (old.northing, new.northing),
            (old.elevation, new.elevation)))
        squared_shift = de * de + dn * dn
        shift = squared_shift.sqrt()
        status = "review" if squared_shift > horizontal_limit * horizontal_limit or abs(dz) > vertical_limit else "within"
        yield new, status, tuple(map(float, (de, dn, dz, shift)))


def write_report(output, rows):
    writer = csv.writer(output)
    writer.writerow(["point_number", "status", "delta_e_m", "delta_n_m", "delta_z_m", "horizontal_m"])
    for point, status, changes in rows:
        writer.writerow([point.number, status, *changes])
