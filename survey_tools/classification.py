"""Standalone thematic classification. See docs/phase4/classification.md."""

import itertools
import math
import sys
from bisect import bisect_left, bisect_right
from dataclasses import dataclass
from decimal import Context, Decimal, localcontext
from fractions import Fraction

METHODS = (
    "equal_interval",
    "quantile",
    "jenks",
    "standard_deviation",
    "pretty",
    "manual",
)
JENKS_LIMIT = 512
Number = int | float


def _numeric(x):
    return (type(x) is float and math.isfinite(x)) or (
        type(x) is int and abs(x) <= sys.float_info.max
    )


@dataclass(frozen=True)
class Classification:
    method: str
    requested_classes: int
    minimum: Number | None
    maximum: Number | None
    mean: Number | None
    median: Number | None
    population_stddev: float | None
    valid: int
    missing: int
    invalid: int
    boundaries: tuple[Number, ...]
    counts: tuple[int, ...]
    labels: tuple[str, ...]
    precision: int
    approximate: bool
    warnings: tuple[str, ...]

    @property
    def effective_classes(self):
        return len(self.counts)

    @property
    def status(self):
        return "approximate" if self.approximate else "exact"

    def index(self, value):
        """Zero-based class or None outside this fitted domain."""
        if (
            not self.counts
            or not _numeric(value)
            or not self.minimum <= value <= self.maximum
        ):
            return None
        return bisect_left(self.boundaries, value, lo=1) - 1


def _moments(data, check):
    # Binary64 denominators are powers of two. Accumulate on their common
    # integer grid so even large offsets cannot cancel the variance.
    scale = total = squares = distinct = 0
    previous = None
    for i, value in enumerate(data):
        if not i % 4096:
            check()
        if value != previous:
            distinct += 1
            previous = value
        num, den = value.as_integer_ratio()
        shift = den.bit_length() - 1
        if shift > scale:
            total <<= shift - scale
            squares <<= 2 * (shift - scale)
            scale = shift
        x = num << (scale - shift)
        total += x
        squares += x * x
    return scale, total, squares, distinct


def _jenks(data, k, scale, distinct, check):
    """Weighted 1-D contiguous least squares with monotone optimal splits."""
    # Retain singleton end values. Limit split candidates, never drop samples.
    middle = min(distinct, JENKS_LIMIT) - 2
    end, sums, squares = [0], [0], [0]
    i = run = total = square = 0
    while i < len(data):
        if not run % 1024:
            check()
        j = bisect_right(data, data[i], i)
        num, den = data[i].as_integer_ratio()
        x = num << (scale + 1 - den.bit_length())
        total += (j - i) * x
        square += (j - i) * x * x
        run += 1
        if (
            run == 1
            or run == distinct
            or (run - 1) * middle // (distinct - 2)
            != (run - 2) * middle // (distinct - 2)
        ):
            end.append(j)
            sums.append(total)
            squares.append(square)
        i = j

    def cost(i, j):
        n = end[j] - end[i]
        return Fraction(n * (squares[j] - squares[i]) - (sums[j] - sums[i]) ** 2, n)

    m = len(end) - 1

    def row(groups, previous):
        check()
        current, cuts = [0] * (m + 1), [0] * (m + 1)

        def solve(left, right, low, high):
            if left > right:
                return
            mid = (left + right) // 2
            current[mid], split = min(
                (previous[i] + cost(i, mid), i) for i in range(low, min(mid, high + 1))
            )
            cuts[mid] = split
            solve(left, mid - 1, low, split)
            solve(mid + 1, right, split, high)

        solve(groups, m, groups - 1, m - 1)
        return current, cuts

    previous = [0] + [cost(0, j) for j in range(1, m + 1)]
    parents = []
    for groups in range(2, k + 1):
        previous, cuts = row(groups, previous)
        parents.append(cuts)
    breaks = []
    for cuts in reversed(parents):
        m = cuts[m]
        breaks.append(data[end[m] - 1])
    return breaks[::-1]


def _edge(r):
    # From magnitude 2**52 every supported observation is integral. The floor
    # gives exactly the same right-closed membership as a fractional cut.
    if r.denominator == 1:
        return r.numerator
    if abs(r) >= 2**52:
        return math.floor(r)
    return float(r)


def _pretty(lo, hi, k):
    # Largest practical number of zero-anchored bins without exceeding k.
    width = (hi - lo) / k
    exponent = len(str(width.numerator)) - len(str(width.denominator))
    unit = Fraction(10) ** exponent
    if unit > width:
        unit /= 10
    for multiplier in (1, 2, Fraction(5, 2), 5, 10, 20, 25, 50):
        step = unit * multiplier
        first = lo // step + 1
        last = math.ceil(hi / step) - 1
        if last - first + 1 < k:
            return [_edge(step * i) for i in range(first, last + 1)]
    raise ArithmeticError("Cannot construct pretty breaks")


def _manual(breaks, classes):
    if not isinstance(breaks, (tuple, list)) or len(breaks) != classes - 1:
        raise ValueError("Supply manual interior upper bounds")
    result = []
    for x in breaks:
        if not _numeric(x) or (result and x <= result[-1]):
            raise ValueError("Expected strictly increasing, finite interior bounds")
        result.append(x)
    return result


def _legend_edges(edges, requested, notes):
    """Display the same endpoint identically on both sides of each cut."""
    for places in range(requested, 18):
        text = [format(Decimal(x), f".{places}f") for x in edges]
        # -0.00 and 0.00 are the same displayed number.
        if all(
            x == y or Decimal(a) != Decimal(b)
            for (x, y), (a, b) in zip(
                itertools.pairwise(edges), itertools.pairwise(text)
            )
        ):
            if places != requested:
                notes.append(
                    f"Legend precision increased from {requested} to {places} decimal places"
                )
            return text, places
    notes.append("Legend switched to round-trip notation for very close boundaries")
    return [str(x) for x in edges], 17


def classify(
    values,
    method="equal_interval",
    classes=5,
    *,
    breaks=None,
    std_interval=1.0,
    precision=2,
    check=lambda: None,
):
    """Fit numeric observations. check() may raise to cancel, as in thematic.plan."""
    if method not in METHODS:
        raise ValueError("Unknown classification method")
    if type(classes) is not int or not 2 <= classes <= 12:
        raise ValueError("Choose 2 to 12 classes")
    if type(precision) is not int or not 0 <= precision <= 17:
        raise ValueError("Choose 0 to 17 decimal places")
    if not _numeric(std_interval) or std_interval <= 0:
        raise ValueError("Expected positive finite standard deviation interval")
    if method != "manual" and breaks is not None:
        raise ValueError("Only manual classification accepts breaks")
    cuts = _manual(breaks, classes) if method == "manual" else []
    check()
    data = []
    missing = invalid = 0
    for i, x in enumerate(values):
        if not i % 4096:
            check()
        if x is None or (isinstance(x, str) and not x.strip()):
            missing += 1
        elif _numeric(x):
            data.append(x if x else 0)
        else:
            invalid += 1
    notes = []
    if missing or invalid:
        notes.append("Missing and invalid observations excluded")
    n = len(data)
    check()
    if not n:
        return Classification(
            method,
            classes,
            None,
            None,
            None,
            None,
            None,
            0,
            missing,
            invalid,
            (),
            (),
            (),
            precision,
            False,
            tuple(notes + ["No valid values"]),
        )
    data.sort()
    scale, total, squares, distinct = _moments(data, check)
    low, high = data[0], data[-1]
    lo, hi = Fraction(low), Fraction(high)
    mean = Fraction(total, n << scale)
    median = (Fraction(data[(n - 1) // 2]) + Fraction(data[n // 2])) / 2
    # Take the square root before conversion to float (variance may overflow).
    with localcontext(Context(prec=80)):
        sigma = Decimal(n * squares - total * total).sqrt() / (n << scale)
    k = min(classes, distinct)
    approximate = False
    if method == "manual":
        if not low < cuts[0] or not cuts[-1] < high:
            raise ValueError("Manual breaks must be inside the observed range")
    elif k == 1:
        notes.append("Constant values form one class")
    else:
        if k < classes:
            notes.append("Reduced to the number of distinct values")
        if method == "equal_interval":
            cuts = [_edge(lo + (hi - lo) * i / k) for i in range(1, k)]
            if cuts[-1] == high:
                # An interior cut rounded to the maximum of adjacent floats.
                cuts[-1] = math.nextafter(high, -math.inf)
        elif method == "quantile":
            cuts = [data[(i * n - 1) // k] for i in range(1, k)]
        elif method == "pretty":
            cuts = _pretty(lo, hi, k)
        elif method == "standard_deviation":
            width = Fraction(sigma) * Fraction(std_interval)
            raw = [mean + (2 * i - k) * width / 2 for i in range(1, k)]
            cuts = [_edge(x) for x in raw if lo <= x < hi]
        elif method == "jenks":
            approximate = distinct > JENKS_LIMIT
            if approximate:
                notes.append(
                    "Approximate Jenks: split candidates limited to 512 weighted groups"
                )
            cuts = _jenks(data, k, scale, distinct, check)
    check()
    upper = sorted({x for x in cuts if low <= x < high}) + [high]
    if len(upper) < k:
        notes.append("Reduced class count: tied, rounded, grid or out-of-range cuts")
    boundaries = (low, *upper)
    stops = [0] + [bisect_right(data, x) for x in upper]
    counts = tuple(b - a for a, b in itertools.pairwise(stops))
    if len(counts) == 1:
        notes.append(
            "Only one effective class. No variation between classes can be shown."
        )
    empty = [str(i) for i, count in enumerate(counts, 1) if not count]
    if empty:
        notes.append("Empty intervals (1-based): " + ", ".join(empty))
    text, precision = _legend_edges(boundaries, precision, notes)
    labels = tuple(
        f"{'(' if i else '['}{text[i]}, {text[i + 1]}]"
        + (" (empty)" if not count else "")
        for i, count in enumerate(counts)
    )
    return Classification(
        method,
        classes,
        low,
        high,
        mean.numerator if mean.denominator == 1 else float(mean),
        median.numerator if median.denominator == 1 else float(median),
        float(sigma),
        n,
        missing,
        invalid,
        boundaries,
        counts,
        labels,
        precision,
        approximate,
        tuple(notes),
    )
