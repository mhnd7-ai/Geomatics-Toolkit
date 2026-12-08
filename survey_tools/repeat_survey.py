"""Compare observations by point number on a common metre grid."""
from decimal import Decimal
import math

from .survey_records import read_points


def compare_points(reference, observed, horizontal, vertical):
    for tolerance in (horizontal, vertical):
        if not math.isfinite(tolerance) or tolerance < 0:
            raise ValueError("Tolerances must be finite and nonnegative (metres)")
    baseline = {p.number: p for p in read_points(reference)}
    latest = {p.number: p for p in read_points(observed)}
    for number in sorted(baseline.keys() | latest.keys()):
        if number not in baseline or number not in latest:
            status = "new" if number in latest else "missing"
            yield latest.get(number, baseline.get(number)), status, (None,) * 4
            continue
        old, new = baseline[number], latest[number]
        # Decimal subtraction keeps inclusive decimal tolerances stable at large eastings.
        de, dn, dz = (float(Decimal(str(b)) - Decimal(str(a))) for a, b in (
            (old.easting, new.easting), (old.northing, new.northing),
            (old.elevation, new.elevation)))
        shift = math.hypot(de, dn)
        status = "review" if shift > horizontal or abs(dz) > vertical else "within"
        yield new, status, (de, dn, dz, shift)

