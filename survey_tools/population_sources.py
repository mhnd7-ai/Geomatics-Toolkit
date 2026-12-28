"""Fixed public endpoints, native pixel windows and non-overlapping mosaics."""
import math
from pathlib import Path

from osgeo import gdal

from .count_grid import CountGrid
from .geo_import import crs
from .geo_reference import conversion
from .geo_store import GeoError, MB, transfer, validate_file

WFP = "https://data.source.coop/wfp/jrc-ghsl-pop/r2023/"
NASA = ("https://gis.earthdata.nasa.gov/portal/rest/services/gpw-v4/"
        "gpw_v4_population_count_adjusted_to_2015_unwpp_country_totals_rev11/ImageServer")


def requests_for(bounds, provider):
    w, s, e, n = bounds
    if not (-180 <= w < e <= 180 and -90 <= s < n <= 90 and e-w <= 180):
        raise GeoError("Select a smaller WGS84 region")
    if provider == 1:
        # Source Cooperative 2025 grid, measured from its native GeoTIFFs.
        left, top = -180.00791616894, 89.0995831777
        span = 9.9999999604
        jobs = []
        for r in range(math.floor((top-n)/span), math.ceil((top-s)/span)):
            for c in range(math.floor((w-left)/span), math.ceil((e-left)/span)):
                name = f"GHS_POP_E2025_GLOBE_R2023A_4326_3ss_V1_0_R{r+1}_C{c+1}.tif"
                jobs.append((name, WFP+name, None))
        if len(jobs) > 8:
            raise GeoError("Select at most eight GHSL tiles per download")
        return jobs
    if provider != 2 or s < -60:
        raise GeoError("Unsupported GPW coverage")
    x, y = math.floor(w*120), math.floor(s*120)
    a, b = math.ceil(e*120), math.ceil(n*120)
    if a-x > 15000 or b-y > 4100 or (a-x)*(b-y) > 32000000:
        raise GeoError("Select a smaller GPW window")
    bbox = ",".join(f"{v/120:.12f}" for v in (x,y,a,b))
    url = (f"{NASA}/exportImage?bbox={bbox}&bboxSR=4326&imageSR=4326&size={a-x},{b-y}"
           "&time=1593576000000&format=tiff&pixelType=F32&interpolation=RSP_NearestNeighbor"
           "&f=image&noData=-9999")
    return [("gpw_adjusted_2020.tif", url, (x, b, a-x, b-y))]


def download(layer, provider, folder, context, check):
    box = layer.extent()
    if layer.crs() != crs(4326):
        op = conversion(layer.crs(), crs(4326), context, {})
        box = op.transformBoundingBox(box)
        if op.fallbackOperationOccurred():
            raise GeoError("Approximate bounds refused")
    jobs = requests_for((box.xMinimum(), box.yMinimum(), box.xMaximum(), box.yMaximum()), provider)
    paths = []
    remaining = 1024*MB
    for name, url, window in jobs:
        check()
        path = Path(folder)/name
        transfer(url, path, check, lambda *_: None, limit=min(remaining, 384*MB), read=90)
        validate_file(path, "tif")
        remaining -= path.stat().st_size
        paths.append((path, url, window))
    return paths


def assemble(entries, source_crs, context, check):
    if not 1 <= len(entries) <= 64:
        raise GeoError("Select 1–64 matching count tiles")
    grids, rectangles = [], []
    for path, url, window in entries:
        check()
        tile = CountGrid(path, source_crs, context, check, adjusted=bool(window))
        if url:
            tile.info.update(origin="provider", download=url)
        ds = tile.dataset
        x, dx, _, y, _, dy = ds.GetGeoTransform()
        if window and (abs(x*120-window[0]) > 1e-6 or abs(y*120-window[1]) > 1e-6
                       or (ds.RasterXSize, ds.RasterYSize) != window[2:]):
            raise GeoError("GPW response differs from requested window")
        if not grids:
            ox, oy, sx, sy = x, y, dx, dy
        elif any(tile.info[k] != grids[0].info[k] for k in
                 ("name", "year", "version", "arcseconds", "nodata")):
            raise GeoError("Mixed population products or epochs")
        i, j = round((x-ox)/sx), round((y-oy)/sy)
        if (abs((x-ox)/sx-i) > 1e-5 or abs((y-oy)/sy-j) > 1e-5
                or abs(dx/sx-1)*ds.RasterXSize > 1e-5 or abs(dy/sy-1)*ds.RasterYSize > 1e-5):
            raise GeoError("Misaligned population grids")
        right, bottom = i+ds.RasterXSize, j+ds.RasterYSize
        if any(i < c and j < d and right > a and bottom > b for a,b,c,d in rectangles):
            raise GeoError("Overlapping population tiles")
        rectangles.append((i,j,right,bottom))
        grids.append(tile)
    receipts = [dict(t.info) for t in grids]
    grid = grids[0]
    if len(grids) > 1:
        vrt = gdal.BuildVRT("", [t.dataset for t in grids], strict=True, resolution="user",
                            xRes=sx, yRes=-sy, resampleAlg="nearest", VRTNodata=-9999)
        if not vrt or vrt.RasterCount != 1:
            raise GeoError("Cannot build native population mosaic")
        grid.sources = [t.dataset for t in grids]
        grid.dataset = vrt
        grid.info.pop("sha256")
        grid.info.update(tiles=receipts, geotransform=list(vrt.GetGeoTransform()))
    return grid, receipts
