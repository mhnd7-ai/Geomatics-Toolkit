"""Read survey CSV files and prepare point imports for Civil 3D or AutoCAD."""

import argparse
from decimal import Decimal
from pathlib import Path


from survey_tools.survey_records import SurveyPoint as SurveyPoint, read_points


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
    handle = output.open("x", encoding="utf-8", newline="\r\n")
    try:
        with handle:
            handle.write("\n".join(lines) + "\n")
    except BaseException:
        output.unlink(missing_ok=True)
        raise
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
