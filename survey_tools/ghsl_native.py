"""Read native GHSL cells in bounded tiles and publish one verified local GeoTIFF."""
import json
import math

import numpy as np
from osgeo import gdal, osr
from qgis.core import QgsRasterLayer

from .geo_store import GeoError, filehash
from .pages import collection

ASSET = "JRC/GHSL/P2023A/GHS_POP/2020"
STEP = 100
X0, Y0 = -18041000, 9000000


def window(bounds, ref):
    src = osr.SpatialReference()
    src.ImportFromEPSG(4326)
    src.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    transform = osr.CoordinateTransformation(src, ref)
    west, south, east, north = bounds
    # Mollweide x reaches its largest magnitude closest to the equator.
    points = [transform.TransformPoint(x, y) for x in (west,east)
              for y in (south,north,max(south,min(0,north)))]
    xs = [(p[0]-X0)/STEP for p in points]
    ys = [(Y0-p[1])/STEP for p in points]
    i, j = math.floor(min(xs)), math.floor(min(ys))
    return i, j, math.ceil(max(xs))-i, math.ceil(max(ys))-j


def fetch(ee, dest, bounds, check):
    ref = osr.SpatialReference()
    ref.SetFromUserInput("ESRI:54009")
    i, j, width, height = window(bounds, ref)
    if not 0 < width*height <= 100000000:
        raise GeoError("Select a smaller GHSL extent (maximum 100 million cells)")
    image = ee.Image(ASSET).select("population_count")
    expr = image.toFloat().unmask(-9999, False).addBands(ee.Image.pixelCoordinates(image.projection()))
    with collection(dest, check) as stage:
        path = stage/"ghsl_2020_mollweide.tif"
        gt = (X0+i*STEP, STEP, 0, Y0-j*STEP, 0, -STEP)
        ds = gdal.GetDriverByName("GTiff").Create(str(path),width,height,1,gdal.GDT_Float32,
                                                  options=["TILED=YES","COMPRESS=DEFLATE"])
        ds.SetGeoTransform(gt)
        ds.SetProjection(ref.ExportToWkt())
        ds.GetRasterBand(1).SetNoDataValue(-9999)
        valid = 0
        for row in range(0,height,512):
            for col in range(0,width,512):
                check()
                w,h = min(512,width-col),min(512,height-row)
                affine = dict(scaleX=STEP,scaleY=-STEP,translateX=gt[0]+col*STEP,translateY=gt[3]-row*STEP)
                grid = dict(crsWkt=ref.ExportToWkt(),affineTransform=affine,dimensions=dict(width=w,height=h))
                tile = ee.data.computePixels(dict(expression=expr,fileFormat="NUMPY_NDARRAY",grid=grid))
                if (tile.shape != (h,w) or
                        not np.allclose(tile["x"],i+col+np.arange(w)+.5,rtol=0,atol=.0001) or
                        not np.allclose(tile["y"],j+row+np.arange(h)[:,None]+.5,rtol=0,atol=.0001)):
                    raise GeoError("GHSL native grid mismatch")
                data = tile["population_count"]
                if not np.isfinite(data).all() or ((data < 0) & (data != -9999)).any():
                    raise GeoError("Invalid GHSL counts")
                valid += int((data >= 0).sum())
                if ds.GetRasterBand(1).WriteArray(data,col,row) != 0:
                    raise GeoError("GHSL write failed")
        ds.FlushCache()
        ds = None
        check()
        ds = gdal.Open(str(path))
        if (not valid or not ds or ds.GetGeoTransform() != gt or not ds.GetSpatialRef().IsSame(ref)
                or ds.GetRasterBand(1).GetNoDataValue() != -9999 or not QgsRasterLayer(str(path),"GHSL","gdal").isValid()):
            raise GeoError("Invalid GHSL export")
        ds = None
        report = dict(state="COMPLETED",asset=ASSET,bounds=bounds,valid=valid,cells=width*height,
                      sha256=filehash(path,check),file=path.name)
        (stage/"status.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    return dict(OUTPUT=str(dest),STATUS=str(dest/"status.json"),GRID=str(dest/path.name))
