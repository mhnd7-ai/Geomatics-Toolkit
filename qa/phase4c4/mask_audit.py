"""Compare a mirror window to a same-epoch reference without resampling."""
import math
import numpy as np
from osgeo import gdal


def audit(reference, mirror):
    a, b = (gdal.Open(str(path)) for path in (reference, mirror))
    if not a or not b or a.RasterCount != 1 or b.RasterCount != 1:
        raise ValueError("Two single-band grids required")
    if not a.GetSpatialRef() or not b.GetSpatialRef() or not a.GetSpatialRef().IsSame(b.GetSpatialRef()):
        raise ValueError("CRS mismatch")
    x, dx, rx, y, ry, dy = a.GetGeoTransform()
    u, du, ru, v, rv, dv = b.GetGeoTransform()
    if any((rx, ry, ru, rv)) or dx <= 0 or dy >= 0:
        raise ValueError("Expected north-up grids")
    w, h = b.RasterXSize, b.RasterYSize
    i, j = round((u-x)/dx), round((v-y)/dy)
    if i < 0 or j < 0 or i+w > a.RasterXSize or j+h > a.RasterYSize:
        raise ValueError("Reference must cover mirror")
    for shift in ((u-x)/dx-i, (v-y)/dy-j, (u-x+w*du)/dx-i-w, (v-y+h*dv)/dy-j-h):
        if not math.isfinite(shift) or abs(shift) > 0.0001:
            raise ValueError("Pixel alignment mismatch")
    ref, copy = a.GetRasterBand(1), b.GetRasterBand(1)
    positive = zeros = unknown = different = 0
    mass = maximum = 0.0
    for row in range(0, h, 256):
        for col in range(0, w, 512):
            size = min(512, w-col), min(256, h-row)
            def read(band, left, top):
                args = (left+col, top+row, *size)
                values = band.ReadAsArray(*args).astype(float)
                valid = band.GetMaskBand().ReadAsArray(*args) != 0
                return values, valid & np.isfinite(values) & (values >= 0)
            r, ok = read(ref, i, j)
            m, visible = read(copy, 0, 0)
            unknown += int((~ok & ~visible).sum())
            zeros += int((ok & ~visible & (r == 0)).sum())
            omitted = r[ok & ~visible & (r > 0)]
            positive += omitted.size
            mass += float(omitted.sum())
            if omitted.size:
                maximum = max(maximum, float(omitted.max()))
            shared = ok & visible
            different += int((~np.isclose(r[shared], m[shared], rtol=1e-6, atol=1e-7)).sum())
    return dict(cells=w*h, masked_positive=positive, masked_zero=zeros,
                masked_unknown=unknown, omitted_sum=mass, omitted_max=maximum,
                different_shared=different)


if __name__ == "__main__":
    import json
    import sys
    print(json.dumps(audit(*sys.argv[1:]), indent=2))
