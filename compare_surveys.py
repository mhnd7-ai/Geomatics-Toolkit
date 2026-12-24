"""Compare two metre-based survey CSVs by point number."""
import argparse
from pathlib import Path

from survey_tools.repeat_survey import compare_points, write_report


def compare_surveys(reference, observed, report, horizontal, vertical):
    rows = list(compare_points(reference, observed, horizontal, vertical))
    path = Path(report)
    output = path.open("x", encoding="utf-8", newline="")
    try:
        with output:
            write_report(output, rows)
    except BaseException:
        path.unlink(missing_ok=True)
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference")
    parser.add_argument("observed")
    parser.add_argument("report")
    parser.add_argument("--horizontal", required=True, type=float, help="Horizontal tolerance in metres")
    parser.add_argument("--vertical", required=True, type=float, help="Vertical tolerance in metres")
    args = parser.parse_args()
    try:
        compare_surveys(**vars(args))
    except (ValueError, OSError) as exc:
        parser.exit(1, f"Error: {exc}\n")
