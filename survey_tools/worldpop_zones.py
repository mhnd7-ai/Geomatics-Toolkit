"""Population counts on a native WorldPop grid, one feature at a time."""
import math

import numpy as np
from qgis.core import QgsGeometry, QgsRectangle

from .geo_catalog import specialized
from .geo_grid import open_grid
from .geo_import import crs
from .geo_reference import conversion
from .geo_store import GeoError
from .thematic import read


class PopulationGrid:
    def __init__(self, path, report, regions, source_crs, context):
        meta = read(path.parent / "metadata.json")
        opts = meta.get("settings", {})
        iso, year = opts.get("iso"), opts.get("year")
        if (report["selected"] != "raster" or report["regions"] != regions
                or meta.get("name") != "WorldPop" or meta.get("units") != "people/cell"
                or meta["quality"]["product"] != "count" or meta["quality"]["resampling"] != "near"
                or not regions or any(r[1] != iso for r in regions)
                or type(year) is not int or meta.get("version") != str(year)
                or meta.get("url") != specialized("worldpop", opts)[0]):
            raise GeoError("Use matching 4B WorldPop counts / اختر بيانات WorldPop لنفس المناطق")
        self.dataset = ds = open_grid(path)
        if (ds.RasterCount != 1 or ds.GetSpatialRef().GetAuthorityCode(None) != "4326"
                or ds.GetRasterBand(1).GetScale() not in (None, 1)
                or ds.GetRasterBand(1).GetOffset() not in (None, 0)):
            raise GeoError("Expected native single-band WorldPop counts in EPSG:4326")
        self.info = dict(iso=iso, year=year, url=meta["url"], sha256=report["sha256"],
                         method="fractional_native_pixel_area", complete=0, incomplete=0)
        self.transform = (conversion(source_crs, crs(4326), context, self.info)
                          if source_crs != crs(4326) else None)

    def estimate(self, geometry, check):
        g = QgsGeometry(geometry)
        if self.transform and (int(g.transform(self.transform)) or self.transform.fallbackOperationOccurred()):
            raise GeoError("Cannot transform polygon to population grid")
        if not g.isGeosValid() or g.isEmpty() or g.area() <= 0 or (g.boundingBox().width() > 180 and
                not self.dataset.GetSpatialRef().IsProjected()):
            raise GeoError("Invalid polygon or dateline crossing / راجع حدود المنطقة")
        engine = QgsGeometry.createGeometryEngine(g.constGet())
        engine.prepareGeometry()
        ds = self.dataset
        band = ds.GetRasterBand(1)
        west, dx, _, north, _, dy = ds.GetGeoTransform()
        box = g.boundingBox()
        left = max(0, math.floor((box.xMinimum()-west)/dx))
        right = min(ds.RasterXSize, math.ceil((box.xMaximum()-west)/dx))
        top = max(0, math.floor((box.yMaximum()-north)/dy))
        bottom = min(ds.RasterYSize, math.ceil((box.yMinimum()-north)/dy))
        pixel_area = -dx * dy
        valid_area = 0.0
        missing = False

        def block(x, y, w, h):
            check()
            rect = QgsRectangle(west+x*dx, north+(y+h)*dy, west+(x+w)*dx, north+y*dy)
            return QgsGeometry.fromRect(rect)

        def parts(x, y, w, h, data, mask, i, j):
            nonlocal valid_area, missing
            tile = block(x, y, w, h)
            if not engine.intersects(tile.constGet()):
                return 0.0
            if engine.contains(tile.constGet()):
                ok = mask[j:j+h, i:i+w] != 0
                valid_area += np.count_nonzero(ok) * pixel_area
                if not ok.all():
                    missing = True
                return float(data[j:j+h, i:i+w][ok].sum(dtype=np.float64))
            if w == h == 1:
                cut = tile.intersection(g)
                if cut.lastError():
                    raise GeoError("Failed population cell intersection")
                area = min(pixel_area, cut.area())
                if area <= 0:
                    return 0.0
                if not mask[j, i]:
                    missing = True
                    return 0.0
                valid_area += area
                return float(data[j, i]) * (area / pixel_area)
            if w >= h:
                k = w // 2
                return (parts(x, y, k, h, data, mask, i, j)
                        + parts(x+k, y, w-k, h, data, mask, i+k, j))
            k = h // 2
            return (parts(x, y, w, k, data, mask, i, j)
                    + parts(x, y+k, w, h-k, data, mask, i, j+k))

        def sums():
            for y in range(top, bottom, 256):
                for x in range(left, right, 256):
                    w, h = min(right-x, 256), min(bottom-y, 256)
                    tile = block(x, y, w, h)
                    if not engine.intersects(tile.constGet()):
                        continue
                    data = band.ReadAsArray(x, y, w, h)
                    mask = band.GetMaskBand().ReadAsArray(x, y, w, h)
                    if data is None or mask is None:
                        raise GeoError("Population grid read failed")
                    valid = data[mask != 0]
                    if not np.isfinite(valid).all() or (valid < 0).any():
                        raise GeoError("Invalid population count / قيمة سكان غير صالحة")
                    yield parts(x, y, w, h, data, mask, 0, 0)

        try:
            observed = math.fsum(sums())
        finally:
            del parts  # release recursive closure and native handles before shutdown
        fraction = min(1.0, valid_area / g.area())
        full = not missing and fraction >= 1 - 1e-8
        self.info["complete" if full else "incomplete"] += 1
        return (observed if full else None, observed if valid_area else None, fraction)
