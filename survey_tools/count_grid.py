"""Local, native-resolution population counts. Never infer counts from density."""
import math
import re

from osgeo import gdal, osr

from .geo_grid import open_grid
from .geo_import import crs
from .geo_reference import conversion
from .geo_store import GeoError, filehash
from .worldpop_zones import PopulationGrid


def product(filename):
    match = re.fullmatch(
        r"GHS_POP_E([0-9]{4})_GLOBE_R2023A_4326_(30|3)ss_V1_0(?:_R[0-9]+_C[0-9]+)?\.tif",
        filename, re.I)
    if match and int(match[1]) in range(1975, 2031, 5):
        year = int(match[1])
        return dict(name="GHSL", dataset="GHS-POP", version="R2023A V1.0",
                    year=year, projection=year > 2020, arcseconds=int(match[2]),
                    attribution="European Commission, Joint Research Centre (JRC), GHS-POP R2023A",
                    url="https://doi.org/10.2905/2FF68A52-5B5B-4A22-8F40-C41DA8332CFE")
    raise GeoError("Expected original GHS-POP count filename / اختر ملف أعداد السكان الأصلي")


class CountGrid(PopulationGrid):
    def __init__(self, path, source_crs, context, check):
        info = product(path.name)
        if not path.is_file() or not path.is_absolute():
            raise GeoError("Local GeoTIFF required")
        digest = filehash(path, check)
        self.dataset = ds = open_grid(path)
        ref = osr.SpatialReference()
        ref.ImportFromEPSG(4326)
        ref.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
        if (ds.RasterCount != 1 or not ds.GetSpatialRef().IsSame(ref)
                or len(ds.GetFileList()) != 1):
            raise GeoError("Expected a self-contained single-band WGS84 GeoTIFF")
        band = ds.GetRasterBand(1)
        x, dx, _, y, _, dy = ds.GetGeoTransform()
        step = info["arcseconds"] / 3600
        if (not math.isclose(dx, step, rel_tol=1e-10)
                or not math.isclose(-dy, step, rel_tol=1e-10)
                or any(abs(v - round(v)) > 1e-5 for v in (x/step, y/step))
                or band.GetScale() not in (None, 1) or band.GetOffset() not in (None, 0)
                or band.DataType not in (gdal.GDT_Float32, gdal.GDT_Float64)
                or band.GetNoDataValue() != -200):
            raise GeoError("Check native alignment, resolution and NoData / راجع مواصفات الشبكة")
        self.info = dict(info, sha256=digest, units="people/cell", complete=0, incomplete=0,
                         origin="local_unverified", method="fractional_native_pixel_area")
        self.transform = (conversion(source_crs, crs(4326), context, self.info)
                          if source_crs != crs(4326) else None)
