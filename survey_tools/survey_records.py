"""Shared metre-based survey CSV reader."""
import csv
import re
from dataclasses import dataclass
from math import isfinite
from pathlib import Path


@dataclass(frozen=True)
class SurveyPoint:
    number: int | str
    easting: float
    northing: float
    elevation: float
    description: str


def read_points(path, *, check=None):
    """Read a UTF-8 comma-delimited CSV with projected X/Y and metre Z values."""
    return list(iter_points(path, check=check))


class OutOfOrder(ValueError):
    """The bounded merge requires a restart with a general index."""


def iter_points(path, *, check=None, ordered=False, preserve_text=False):
    """Validate incrementally. Only publish after consuming the entire iterator."""
    previous = 0
    used_numbers = set()
    required = {"point_number", "easting", "northing", "elevation"}
    with Path(path).open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source, strict=True)
        try:
            fields = reader.fieldnames
            if not fields or not required.issubset(fields):
                raise ValueError("Required CSV headers: " + ", ".join(sorted(required)))
            if len(set(fields)) != len(fields) or any(not name.strip() for name in fields):
                raise ValueError("CSV headers must be nonempty and unique")
            for row in reader:
                if check:
                    check()
                line = reader.line_num
                number, point = parse_record(row, line, previous, used_numbers, ordered, preserve_text)
                yield point
                previous = number
                if not ordered:
                    used_numbers.add(number)
        except csv.Error as exc:
            raise ValueError(f"CSV line {reader.line_num}: {exc}") from exc
    if not previous:
        raise ValueError("The CSV does not contain any points")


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




def parse_record(row, line, previous, used_numbers, ordered, preserve_text):
    required = ("point_number", "easting", "northing", "elevation")
    if None in row or not all(k in row for k in required) or any(not isinstance(v, str) for v in row.values()):
        raise ValueError(f"CSV line {line}: incorrect number of columns")
    raw_number = row["point_number"].strip()
    if not re.fullmatch(r"[0-9]{1,10}", raw_number):
        raise ValueError(f"CSV line {line}: invalid point_number")
    number = int(raw_number)
    if not 1 <= number <= 2147483647:
        raise ValueError(f"CSV line {line}: point_number is out of range")
    if ordered and number < previous:
        raise OutOfOrder()
    if number == previous or number in used_numbers:
        raise ValueError(f"CSV line {line}: duplicate point_number {number}")
    coordinates = [
        _coordinate(row[field], field, line)
        for field in ("easting", "northing", "elevation")
    ]
    description = row.get("description") or ""
    if not preserve_text:
        description = description.strip()
    if any(ord(char) < 32 or ord(char) == 127 for char in description):
        raise ValueError(f"CSV line {line}: control character in description")
    if len(description) > 254:
        raise ValueError(f"CSV line {line}: description exceeds 254 characters")
    return number, SurveyPoint(raw_number if preserve_text else number, *coordinates, description)
