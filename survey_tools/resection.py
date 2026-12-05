"""Three-point planar resection from clockwise horizontal circle readings."""
import math
from itertools import permutations


def solve(observations, tr):
    """Return station, circle orientation, reference order, angles and ray checks."""
    if len(observations) != 3 or not all(
        len(row) == 3 and all(map(math.isfinite, row)) for row in observations
    ):
        raise ValueError(tr("Enter three finite E, N, direction rows.", "أدخل ثلاث قراءات رقمية منتهية للشرق والشمال والاتجاه."))
    directions = [math.radians(row[2] % 360) for row in observations]

    # Use the shared sight A with the best-conditioned pair of observed angles.
    def separation(order):
        a, b, c = order
        return min(abs(math.sin(directions[i] - directions[a])) for i in (b, c))

    order = max(permutations(range(3)), key=separation)
    a, b, c = order
    if separation(order) < 1e-7:
        raise ValueError(tr("Sight directions are too close to parallel.", "اتجاهات الرصد متقاربة من التوازي."))
    east, north = observations[a][:2]
    offsets = [(observations[i][0] - east, observations[i][1] - north) for i in (b, c)]
    scale = max(math.hypot(*v) for v in offsets)
    (bx, by), (cx, cy) = offsets
    if not scale or abs(bx * cy - by * cx) < 1e-9 * scale**2:
        raise ValueError(tr("Use three distinct, non-collinear controls.", "استخدم ثلاث نقاط ضبط مختلفة لا تقع على خط واحد."))
    angles = [(directions[i] - directions[a]) % math.tau for i in (b, c)]
    # Each observed angle constrains h = station - A to h.h = h.K.
    vectors = [(x + y / math.tan(angle), y - x / math.tan(angle))
               for (x, y), angle in zip(offsets, angles)]
    dx, dy = (vectors[0][i] - vectors[1][i] for i in range(2))
    length = math.hypot(dx, dy)
    if length <= 1e-6 * max(scale, *(math.hypot(*v) for v in vectors)):
        raise ValueError(tr("Danger circle or weak intersection. Choose another control.",
                            "تقاطع ضعيف أو دائرة الخطر. اختر نقطة ضبط أخرى."))
    nx, ny = -dy / length, dx / length
    projection = nx * vectors[0][0] + ny * vectors[0][1]
    station = (east + projection * nx, north + projection * ny)
    bearings = []
    for x, y, _ in observations:
        de, dn = x - station[0], y - station[1]
        if math.hypot(de, dn) < 1e-9 * scale:
            raise ValueError(tr("Station coincides with a control.", "المحطة منطبقة على نقطة ضبط."))
        bearings.append(math.atan2(de, dn))
    orientation = (bearings[a] - directions[a]) % math.tau
    checks = [math.degrees(math.remainder(z - r - orientation, math.tau))
              for z, r in zip(bearings, directions)]
    if max(map(abs, checks)) > 1e-5:
        raise ValueError(tr("Directions are inconsistent. Check the row order and clockwise sense.",
                            "الاتجاهات غير متسقة. راجع ترتيب النقاط واتجاه دوران القراءات."))
    return station, math.degrees(orientation), order, list(map(math.degrees, angles)), vectors, checks
