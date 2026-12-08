"""Compare observations by point number on a common metre grid."""
from decimal import Decimal
import math

from .survey_records import read_points


def compare_points(reference, observed, horizontal, vertical):
    for tolerance in (horizontal, vertical):
        if not math.isfinite(tolerance) or tolerance < 0:
            raise ValueError("Tolerances must be finite and nonnegative (metres)")
    horizontal_limit = Decimal(str(horizontal))
    vertical_limit = Decimal(str(vertical))
    baseline = {p.number: p for p in read_points(reference)}
    latest = {p.number: p for p in read_points(observed)}
    for number in sorted(baseline.keys() | latest.keys()):
        if number not in baseline or number not in latest:
            status = "new" if number in latest else "missing"
            yield latest.get(number, baseline.get(number)), status, (None,) * 4
            continue
        old, new = baseline[number], latest[number]
        # Decimal subtraction keeps inclusive decimal tolerances stable at large eastings.
        de, dn, dz = (Decimal(str(b)) - Decimal(str(a)) for a, b in (
            (old.easting, new.easting), (old.northing, new.northing),
            (old.elevation, new.elevation)))
        squared_shift = de * de + dn * dn
        shift = squared_shift.sqrt()
        status = "review" if squared_shift > horizontal_limit * horizontal_limit or abs(dz) > vertical_limit else "within"
        yield new, status, tuple(map(float, (de, dn, dz, shift)))

