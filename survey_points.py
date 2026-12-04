"""Read survey CSV files and prepare point imports for Civil 3D or AutoCAD."""

import argparse
import csv
import re
from dataclasses import dataclass
from decimal import Decimal
from math import isfinite
from pathlib import Path


@dataclass(frozen=True)
class SurveyPoint:
    number: int
    easting: float
    northing: float
    elevation: float
    description: str


def read_points(path):
    """Read a UTF-8 comma-delimited CSV with projected X/Y and metre Z values."""
    points = []
    used_numbers = set()
    required = {"point_number", "easting", "northing", "elevation"}
    with Path(path).open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source, strict=True)
        try:
            fields = reader.fieldnames
            if not fields or not required.issubset(fields):
                raise ValueError("Required CSV headers: " + ", ".join(sorted(required)))
            if len(set(fields)) != len(fields) or "" in fields:
                raise ValueError("CSV headers must be nonempty and unique")
            for row in reader:
                line = reader.line_num
                if None in row or any(value is None for value in row.values()):
                    raise ValueError(f"CSV line {line}: incorrect number of columns")
                raw_number = row["point_number"].strip()
                if not re.fullmatch(r"[0-9]{1,10}", raw_number):
                    raise ValueError(f"CSV line {line}: invalid point_number")
                number = int(raw_number)
                if not 1 <= number <= 2147483647:
                    raise ValueError(f"CSV line {line}: point_number is out of range")
                if number in used_numbers:
                    raise ValueError(f"CSV line {line}: duplicate point_number {number}")
                coordinates = [
                    _coordinate(row[field], field, line)
                    for field in ("easting", "northing", "elevation")
                ]
                description = row.get("description", "").strip()
                if any(ord(char) < 32 or ord(char) == 127 for char in description):
                    raise ValueError(f"CSV line {line}: control character in description")
                if len(description) > 254:
                    raise ValueError(f"CSV line {line}: description exceeds 254 characters")
                points.append(SurveyPoint(number, *coordinates, description))
                used_numbers.add(number)
        except csv.Error as exc:
            raise ValueError(f"CSV line {reader.line_num}: {exc}") from exc
    if not points:
        raise ValueError("The CSV does not contain any points")
    return points


def _coordinate(value, field, line):
    value = value.strip()
    if not re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[Ee][+-]?[0-9]+)?", value):
        raise ValueError(f"CSV line {line}: {field} must be a decimal number")
    number = float(value)
    if not isfinite(number):
        raise ValueError(f"CSV line {line}: {field} must be finite")
    significand = value.lower().partition("e")[0]
    if number == 0 and any(digit in "123456789" for digit in significand):
        raise ValueError(f"CSV line {line}: {field} is too close to zero to store")
    return number


def write_cad_points(source, destination, target):
    """Create a new headerless PNEZD or XYZ file without replacing existing data."""
    points = read_points(source)
    if target not in ("civil3d", "autocad"):
        raise ValueError(f"Unsupported CAD target: {target}")

    lines = []
    for point in points:
        x, y, z = (format(Decimal(str(value)), "f") for value in (
            point.easting, point.northing, point.elevation
        ))
        if target == "civil3d":
            if any(char in point.description for char in ',\"'):
                raise ValueError(
                    f"Point {point.number}: a Civil 3D description cannot contain commas or quotes"
                )
            lines.append(f"{point.number},{y},{x},{z},{point.description}")
        else:
            lines.append(f"{x},{y},{z}")
    output = Path(destination)
    with output.open("x", encoding="utf-8", newline="\r\n") as handle:
        handle.write("\n".join(lines) + "\n")
    return len(points)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", choices=("civil3d", "autocad"))
    parser.add_argument("source", help="Input survey CSV")
    parser.add_argument("destination", help="New CAD point file")
    args = parser.parse_args()
    try:
        count = write_cad_points(args.source, args.destination, args.target)
    except (ValueError, OSError, ArithmeticError) as exc:
        parser.exit(1, f"Error: {exc}\n")
    print(f"Exported {count} points to {args.destination}")


if __name__ == "__main__":
    main()
