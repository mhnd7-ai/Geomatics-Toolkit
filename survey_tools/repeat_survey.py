"""Compare observations by point number on a common metre grid."""
from decimal import Decimal
import csv
import math

from .survey_records import iter_points


def _pairs(reference, observed, check, ordered):
    if ordered:
        left, right = (iter_points(path, check=check, ordered=True) for path in (reference, observed))
        old, new = next(left), next(right)
        while old or new:
            if not new or (old and old.number < new.number):
                yield old, None
                old = next(left, None)
            elif not old or new.number < old.number:
                yield None, new
                new = next(right, None)
            else:
                yield old, new
                old, new = next(left, None), next(right, None)
        return
    baseline = {p.number: p for p in iter_points(reference, check=check)}
    latest = {p.number: p for p in iter_points(observed, check=check)}
    for number in sorted(baseline.keys() | latest.keys()):
        yield baseline.pop(number, None), latest.pop(number, None)


def compare_points(reference, observed, horizontal, vertical, *, check=None, ordered=False):
    for tolerance in (horizontal, vertical):
        if not math.isfinite(tolerance) or tolerance < 0:
            raise ValueError("Tolerances must be finite and nonnegative (metres)")
    horizontal_limit = Decimal(str(horizontal))
    vertical_limit = Decimal(str(vertical))
    for old, new in _pairs(reference, observed, check, ordered):
        if check:
            check()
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
