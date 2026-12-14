"""File exchange for projected control, oriented total station shots and NMEA GGA."""
import csv
import math
import re
from collections import Counter
from decimal import Decimal
from functools import reduce
from operator import xor
from pathlib import Path

from survey_points import read_points


def export_rows(destination, rows):
    """Create a new file. Remove an incomplete report if parsing or writing fails."""
    path = Path(destination)
    stream = path.open("x", encoding="utf-8", newline="")
    try:
        with stream:
            csv.writer(stream).writerows(rows)
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def export_control(source, destination, metashape=False):
    points = read_points(source)
    rows = []
    if metashape:
        rows.append(("label", "easting", "northing", "elevation"))
    for p in points:
        coordinates = [format(Decimal(str(v)), "f") for v in (p.easting, p.northing, p.elevation)]
        rows.append((p.number, *coordinates))
    export_rows(destination, rows)
    return len(points)


def finite(text):
    value = float(text)
    if not math.isfinite(value):
        raise ValueError("Expected a finite number")
    return value


def reduce_shots(source, destination):
    fields = ("point_number", "station_e", "station_n", "station_z", "instrument_h",
              "prism_h", "azimuth_deg", "zenith_deg", "slope_m")
    rows = [("point_number", "easting", "northing", "elevation")]
    seen = set()
    with Path(source).open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        if len(reader.fieldnames or []) != len(fields) or set(reader.fieldnames) != set(fields):
            raise ValueError("Required headers: " + ",".join(fields))
        for row in reader:
            try:
                if None in row or None in row.values():
                    raise ValueError("Incorrect column count")
                label = row["point_number"].strip()
                if not re.fullmatch(r"[1-9][0-9]{0,9}", label) or int(label) > 2147483647 or label in seen:
                    raise ValueError("Expected a unique positive point number up to 2147483647")
                e, n, z, hi, ht, azimuth, zenith, slope = [finite(row[f]) for f in fields[1:]]
                if min(hi, ht) < 0 or slope <= 0 or not (0 <= zenith <= 180 and 0 <= azimuth < 360):
                    raise ValueError("Check heights, slope distance and angles")
                az, zen = map(math.radians, (azimuth, zenith))
                horizontal = slope * math.sin(zen)
                xyz = (e + horizontal * math.sin(az), n + horizontal * math.cos(az),
                       z + hi + slope * math.cos(zen) - ht)
                if not all(map(math.isfinite, xyz)):
                    raise ValueError("Coordinate outside numeric range")
                rows.append((label, *(f"{v:.6f}" for v in xyz)))
                seen.add(label)
            except ValueError as error:
                raise ValueError(f"Line {reader.line_num}: {error}") from error
    if not seen:
        raise ValueError("No observations found")
    export_rows(destination, rows)
    return len(seen)


def degrees_minutes(field, hemisphere, latitude):
    width, limit, choices = (2, 90, ("N", "S")) if latitude else (3, 180, ("E", "W"))
    if not re.fullmatch(r"[0-9]{%d}[0-9]{2}(?:\.[0-9]+)?" % width, field) or hemisphere not in choices:
        raise ValueError("Invalid geographic coordinate")
    minutes = float(field[width:])
    value = int(field[:width]) + minutes / 60
    if minutes >= 60 or value > limit:
        raise ValueError("Geographic coordinate outside range")
    return round(-value if hemisphere == choices[1] else value, 9)


def audit_gga(source, destination):
    """Write the audit CSV and return its number of data rows."""
    return sum(audit_gga_statuses(source, destination).values())


def audit_gga_statuses(source, destination):
    """Write the audit CSV and return the frequencies of its status values."""
    header = ("line", "utc", "fix_quality", "satellites", "hdop", "latitude_deg",
              "longitude_deg", "msl_height_m", "status")
    statuses = Counter()

    def observations():
        with Path(source).open(encoding="ascii", errors="surrogateescape", newline="") as stream:
            for line_no, raw in enumerate(stream, 1):
                line = raw.strip()
                if not re.match(r"^\$[A-Z]{2}GGA,", line):
                    continue
                if not line.isascii():
                    yield (line_no, "", "", "", "", "", "", "", "decode_error")
                    continue
                body, _, check = line[1:].partition("*")
                if not re.fullmatch("[0-9a-fA-F]{2}", check) or reduce(xor, body.encode(), 0) != int(check, 16):
                    yield (line_no, "", "", "", "", "", "", "", "checksum_error")
                    continue
                fields = body.split(",")
                try:
                    utc = fields[1]
                    # Allow an unavailable time and the UTC leap second at day end.
                    if utc and not re.fullmatch(r"(?:(?:[01][0-9]|2[0-3])[0-5][0-9][0-5][0-9]|235960)(?:\.[0-9]+)?", utc):
                        raise ValueError("Invalid UTC time")
                    fix = int(fields[6])
                    if fix == 0:
                        yield (line_no, fields[1], 0, "", "", "", "", "", "no_fix")
                        continue
                    if fix < 0:
                        raise ValueError("Invalid quality")
                    lat = degrees_minutes(fields[2], fields[3], True)
                    lon = degrees_minutes(fields[4], fields[5], False)
                    sats = int(fields[7]) if fields[7] else ""
                    hdop = finite(fields[8]) if fields[8] else ""
                    height = finite(fields[9]) if fields[9] else ""
                    if (height != "" and fields[10] != "M") or (sats != "" and sats < 0) or (hdop != "" and hdop < 0):
                        raise ValueError("Invalid GGA units or quality")
                    status = {4: "rtk_fixed", 5: "rtk_float"}.get(fix, "other_fix")
                    yield (line_no, fields[1], fix, sats, hdop, lat, lon, height, status)
                except (ValueError, IndexError):
                    yield (line_no, "", "", "", "", "", "", "", "invalid_record")

    def report():
        yield header
        for row in observations():
            statuses[row[-1]] += 1
            yield row
        if not statuses:
            raise ValueError("No NMEA GGA sentences found")

    export_rows(destination, report())
    return statuses
