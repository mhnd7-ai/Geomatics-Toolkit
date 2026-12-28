"""Controlled native cells on real boundaries, without requiring provider downloads."""
import math

import numpy as np
from osgeo import gdal, osr
from qgis.core import QgsGeometry, QgsRectangle, QgsVariantUtils, QgsProcessingException

from checks import check, options, prepare, record

PRODUCTS = [
    ("GHSL", "GHS_POP_E2020_GLOBE_R2023A_4326_30ss_V1_0_R6_C22.tif", -200),
]


def write(path, x, y, values, nodata, step=1/120):
    rows, cols = values.shape
    ds = gdal.GetDriverByName("GTiff").Create(str(path), cols, rows, 1, gdal.GDT_Float64)
    ref = osr.SpatialReference()
    ref.ImportFromEPSG(4326)
    ds.SetProjection(ref.ExportToWkt())
    ds.SetGeoTransform((x, step, 0, y, 0, -step))
    band = ds.GetRasterBand(1)
    band.SetNoDataValue(nodata)
    band.WriteArray(values)
    ds.FlushCache()


def verify(tmp):
    from worldpop_test import density
    cache, opts = options(tmp)
    base = tmp/"native"
    rows = [record(QgsGeometry.fromRect(QgsRectangle(a/120, 0, b/120, 1/120)),
                   "local", "EGY", 1, "test", str(i), str(i))
            for i, (a, b) in enumerate([(.25, .75), (.75, 2), (2, 3), (3, 5)])]
    prepare(cache, check, check, rows, dict(opts, source="coverage"), base)
    for name, filename, nodata in PRODUCTS:
        path = tmp/filename
        values = np.array([[100., 20., 0., 7., nodata]])
        write(path, 0, 1/120, values, nodata)
        info, features = density(base, tmp/name, WORLDPOP="", COUNT_GRID=str(path))
        by = {f["code"]: f for f in features}
        assert info["count_grid"]["name"] == name and info["count_grid"]["year"] == 2020
        assert info["count_grid"]["complete"] == 3
        for key, expected in enumerate([50, 45, 0]):
            assert math.isclose(by[str(key)]["wp_total"], expected)
        assert QgsVariantUtils.isNull(by["3"]["wp_total"])
        assert math.isclose(by["3"]["wp_observed"], 7)
        assert math.isclose(by["3"]["wp_fraction"], .5)
        for i, (file, value, step) in enumerate([
                ("population_density.tif", 1, 1/120), (filename, -1, 1/120),
                (filename, np.nan, 1/120), (filename, 1, 1/100)]):
            values[0, 0] = value
            write(tmp/file, 0, 1/120, values, nodata, step)
            dest = tmp/(name+"-bad-"+str(i))
            try:
                density(base, dest, WORLDPOP="", COUNT_GRID=str(tmp/file))
            except QgsProcessingException:
                assert not dest.exists()
            else:
                raise AssertionError(dest)
        print(name, "fraction, NoData, zero and rejection cases passed", flush=True)


def international(tmp, base, code, polygon):
    from worldpop_test import density
    p = polygon.pointOnSurface().asPoint()
    x, y = math.floor(p.x()*120)/120, math.ceil(p.y()*120)/120
    box = QgsGeometry.fromRect(QgsRectangle(x, y-3/120, x+3/120, y))
    expected = polygon.intersection(box).area() * 14400 * 10
    assert expected > 0
    for name, filename, nodata in PRODUCTS:
        path = tmp/filename
        write(path, x, y, np.full((3, 3), 10.), nodata)
        info, features = density(base, tmp/(code+"-"+name), WORLDPOP="", COUNT_GRID=str(path), METRIC=5)
        f = features[0]
        assert info["count_grid"]["incomplete"] == 1 and QgsVariantUtils.isNull(f["wp_total"])
        assert math.isclose(f["wp_observed"], expected, rel_tol=1e-7)
        assert math.isclose(f["wp_fraction"], expected / (144000 * polygon.area()), rel_tol=1e-7)
        print(name, "partial coverage passed", code, flush=True)
