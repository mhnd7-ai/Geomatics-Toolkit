"""Transform coordinates with EPSG codes using longitude/easting first."""
import argparse
import math

from pyproj import Transformer
from pyproj.exceptions import ProjError


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source")
    parser.add_argument("target")
    parser.add_argument("x", type=float)
    parser.add_argument("y", type=float)
    args = parser.parse_args()
    if not all(map(math.isfinite, (args.x, args.y))):
        parser.error("Coordinates must be finite")
    try:
        transformer = Transformer.from_crs(args.source, args.target, always_xy=True)
        result = transformer.transform(args.x, args.y, errcheck=True)
    except ProjError as exc:
        parser.error(str(exc))
    if not all(map(math.isfinite, result)):
        parser.error("Transformed coordinates are outside the numeric range")
    print(*result)
