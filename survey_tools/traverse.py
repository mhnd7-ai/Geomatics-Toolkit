"""Equal-weight angular adjustment and Bowditch balance of a simple closed loop."""
import math


def adjust_traverse(easting, northing, first_azimuth, legs, clockwise=True):
    """Each leg is (departure station, interior degrees, outgoing horizontal metres)."""
    if not all(map(math.isfinite, (easting, northing, first_azimuth))) or not 0 <= first_azimuth < 360:
        raise ValueError("Check start coordinates and first azimuth [0, 360).")
    count = len(legs)
    if count < 3 or len({name for name, _, _ in legs}) != count:
        raise ValueError("Enter at least three distinct stations, each once.")
    for name, angle, distance in legs:
        if not name.strip() or not 0 < angle < 360 or not math.isfinite(distance) or distance <= 0:
            raise ValueError("Each station needs an interior angle (0–360°) and a positive distance.")
    error = math.fsum(angle for _, angle, _ in legs) - (count - 2) * 180
    correction = -error / count
    perimeter = math.fsum(distance for _, _, distance in legs)
    sign = 1 if clockwise else -1
    raw_az = az = first_azimuth
    raw_e, raw_n = easting, northing
    increments = []
    for index, (name, angle, length) in enumerate(legs):
        fixed_angle = angle + correction
        if not 0 < fixed_angle < 360:
            raise ValueError("Angular correction produced an invalid interior angle.")
        if index:
            raw_az += sign * (180 - angle)
            az += sign * (180 - fixed_angle)
        raw_e += length * math.sin(math.radians(raw_az))
        raw_n += length * math.cos(math.radians(raw_az))
        increments.append((raw_e, raw_n, length * math.sin(math.radians(az)),
                           length * math.cos(math.radians(az)), fixed_angle, az % 360))
    fe = math.fsum(item[2] for item in increments)
    fn = math.fsum(item[3] for item in increments)
    east, north = easting, northing
    rows = []
    for index, (raw_e, raw_n, de, dn, angle, azimuth) in enumerate(increments):
        name, _, length = legs[index]
        target = legs[(index + 1) % count][0]
        ce, cn = -fe * (length / perimeter), -fn * (length / perimeter)
        start = (east, north)
        east, north = east + de + ce, north + dn + cn
        if index == count - 1:
            east, north = easting, northing  # eliminate floating-point closure residue
        rows.append((start, (east, north), (name, target, angle, azimuth, length,
                                              ce, cn, raw_e, raw_n, east, north)))
    return rows, error, fe, fn, perimeter
