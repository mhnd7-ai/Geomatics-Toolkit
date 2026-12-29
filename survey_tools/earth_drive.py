"""Fetch one uniquely named GPW export, verify it before publishing."""
import math
import re
from tempfile import TemporaryDirectory
from time import sleep

import numpy as np
from qgis.core import QgsRasterLayer

from .count_grid import CountGrid
from .geo_import import crs
from .geo_store import GeoError, filehash
from .publication import publish


def client(ee):
    from googleapiclient.discovery import build
    return build("drive", "v3", credentials=ee.data.get_persistent_credentials(),
                 cache_discovery=False, static_discovery=True).files()


def stream(files, item, target, check):
    from googleapiclient.http import MediaIoBaseDownload
    with target.open("xb") as out:
        reader = MediaIoBaseDownload(out, files.get_media(fileId=item["id"]), chunksize=4*1024**2)
        done = False
        while not done:
            check()
            before = out.tell()
            _, done = reader.next_chunk(num_retries=2)
            if out.tell() > int(item["size"]) or out.tell() == before:
                raise GeoError("Invalid Drive transfer length")


def retrieve(ee, spec, description, dest, context, check):
    prefix = spec["drive_prefix"]
    if (not re.fullmatch(r"ee_gpw_v4_population_count_rev11_(2000|2005|2010|2015|2020)_30_sec_[a-f0-9]{24}", prefix)
            or prefix != description):
        raise GeoError("Task does not match the original Drive export")
    filename = prefix.rsplit("_", 1)[0] + ".tif"
    files = client(ee)
    for attempt in range(5):
        check()
        page = files.list(q=f"name = '{prefix}.tif' and trashed = false and 'me' in owners",
                          spaces="drive", fields="nextPageToken,incompleteSearch,files(id,size,sha256Checksum)",
                          pageSize=2).execute(num_retries=2)
        items = page.get("files", [])
        if page.get("incompleteSearch") or page.get("nextPageToken") or len(items) > 1:
            raise GeoError("Ambiguous Drive export")
        if items:
            break
        if attempt < 4:
            sleep(2)
    if not items:
        raise GeoError("Drive file not visible. Resume the task later.")
    item = items[0]
    if not 0 < int(item.get("size", 0)) <= 600*1024**2 or not item.get("sha256Checksum"):
        raise GeoError("Missing checksum or unsupported Drive file size")
    with TemporaryDirectory(dir=dest) as folder:
        from pathlib import Path
        path = Path(folder)/filename
        stream(files, item, path, check)
        if path.stat().st_size != int(item["size"]) or filehash(path, check) != item["sha256Checksum"]:
            raise GeoError("Drive integrity check failed")
        grid = CountGrid(path, crs(4326), context, check)
        ds = grid.dataset
        x, dx, _, y, _, dy = ds.GetGeoTransform()
        actual = (x, y+dy*ds.RasterYSize, x+dx*ds.RasterXSize, y)
        if (len(spec["bounds"]) != 4 or grid.info["nodata"] != -9999 or
                any(not math.isclose(a,b,abs_tol=1e-7,rel_tol=0) for a,b in zip(actual,spec["bounds"]))):
            raise GeoError("Unexpected GPW extent or NoData")
        band = ds.GetRasterBand(1)
        valid = 0
        for row in range(0, ds.RasterYSize, 128):
            check()
            data = band.ReadAsArray(0,row,ds.RasterXSize,min(128,ds.RasterYSize-row))
            if data is None or not np.isfinite(data).all() or ((data < 0) & (data != -9999)).any():
                raise GeoError("Unreadable or invalid GPW counts")
            valid += int(np.count_nonzero(data != -9999))
        del band, ds, grid
        layer = QgsRasterLayer(str(path), "GPW", "gdal")
        if not valid or not layer.isValid():
            raise GeoError("No valid GPW data")
        del layer
        publish(path, dest/filename, check)
    return dict(file=filename, sha256=item["sha256Checksum"], valid_cells=valid)
