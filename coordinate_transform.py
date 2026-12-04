"""Transform coordinates with EPSG codes using longitude/easting first."""
import argparse
from pyproj import Transformer
if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source")
    p.add_argument("target")
    p.add_argument("x",type=float)
    p.add_argument("y",type=float)
    a=p.parse_args()
    print(*Transformer.from_crs(a.source,a.target,always_xy=True).transform(a.x,a.y,errcheck=True))
