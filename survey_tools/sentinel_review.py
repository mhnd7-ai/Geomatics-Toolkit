"""Opt-in Sentinel-2 L2A visual evidence for one small area per run."""

import json
import math
import re
from datetime import date, datetime

from .geo_store import GeoError, safe_url

CATALOGUE = "https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a/items"
ROOT = "https://sentinel-cogs.s3.us-west-2.amazonaws.com/sentinel-s2-l2a-cogs/"
CLEAR = {4, 5, 6}


def search_url(points):
    cells = {(math.floor(x * 10), math.floor(y * 10)) for x, y in points}
    if len(cells) != 1 or len(points) > 500:
        raise ValueError("Use at most 500 points within one 0.1 degree grid cell")
    x, y = next(iter(cells))
    if not -1800 <= x < 1800 or not -800 <= y < 840:
        raise ValueError("Outside Sentinel review grid")
    return f"{CATALOGUE}?bbox={x / 10:.2f},{y / 10:.2f},{(x + 1) / 10:.2f},{(y + 1) / 10:.2f}&limit=30"


def scenes(path):
    data = json.loads(path.read_bytes())
    found = []
    if data["type"] != "FeatureCollection" or len(data["features"]) > 30:
        raise ValueError("Invalid STAC response")
    for f in data["features"]:
        m = re.fullmatch(
            r"S2[ABC]_([0-9]{2})([A-Z])([A-Z]{2})_([0-9]{8})_[0-9]+_L2A", f["id"]
        )
        if not m or f["collection"] != "sentinel-2-l2a":
            continue
        props = f["properties"]
        day = datetime.strptime(m[4], "%Y%m%d").date()
        cloud = props["eo:cloud_cover"]
        if (
            day > date.today()
            or props["datetime"][:10] != day.isoformat()
            or not 0 <= cloud <= 100
        ):
            continue
        epsg = (32600 if m[2] >= "N" else 32700) + int(m[1])
        if props["proj:epsg"] != epsg:
            continue
        base = f"{ROOT}{int(m[1])}/{m[2]}/{m[3]}/{day.year}/{day.month}/{f['id']}/"
        links = {k: f["assets"][k]["href"] for k in ("visual", "scl")}
        if links != {"visual": base + "TCI.tif", "scl": base + "SCL.tif"}:
            continue
        for url in links.values():
            safe_url(url)
        found.append(
            {
                "scene": f["id"],
                "cloud_pct": cloud,
                "epsg": epsg,
                "date": day.isoformat(),
                **links,
            }
        )
    if not found:
        raise ValueError("No supported Sentinel scenes")
    return sorted(found, key=lambda f: (f["cloud_pct"], f["scene"]))


def quality(values, center):
    if not values or center not in CLEAR:
        return False
    return sum(v in CLEAR for v in values) >= 0.8 * len(values)


def grid(path, epsg, res):
    from osgeo import gdal

    ds = gdal.OpenEx(str(path), gdal.OF_RASTER, allowed_drivers=["GTiff"])
    n = 109800 // res
    if (
        not ds
        or ds.RasterCount != (1 if res == 20 else 3)
        or ds.RasterXSize != n
        or ds.RasterYSize != n
        or not ds.GetSpatialRef()
        or ds.GetSpatialRef().GetAuthorityCode(None) != str(epsg)
        or any(
            ds.GetRasterBand(i + 1).DataType != gdal.GDT_Byte
            for i in range(ds.RasterCount)
        )
        or ds.GetGeoTransform()[1:3] != (res, 0)
        or ds.GetGeoTransform()[4:] != (0, -res)
    ):
        raise GeoError("Unexpected Sentinel grid")
    return ds


def screen(cache, points, stage, check):
    from osgeo import gdal, osr

    from .health_data import retrieve

    audit = {
        "failures": [],
        "attempts": [],
        "credit": "Contains modified Copernicus Sentinel-2 data via Element 84 Earth Search",
    }
    url = search_url(points)
    choices, audit["catalogue"] = retrieve(
        cache, [(url, "json", scenes)], audit["failures"], check
    )
    output = {}
    for choice in (choices or [])[:2]:
        check()
        pending = {}
        audit["attempts"].append(choice)
        epsg = choice["epsg"]
        src, dst = osr.SpatialReference(), osr.SpatialReference()
        src.ImportFromEPSG(4326)
        src.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
        dst.ImportFromEPSG(epsg)
        transform = osr.CoordinateTransformation(src, dst)
        try:
            with cache.fetch(
                choice["scl"], "tif", check, validate=lambda p, e=epsg: grid(p, e, 20)
            ) as (path, info):
                choice["mask_sha256"] = info["sha256"]
                mask = grid(path, epsg, 20)
                x0, _, _, y0, _, _ = mask.GetGeoTransform()
                try:
                    for i, point in enumerate(points):
                        check()
                        if i in output:
                            continue
                        x, y, _ = transform.TransformPoint(*point)
                        col, row = math.floor((x - x0) / 10), math.floor((y0 - y) / 10)
                        if not (50 <= col < 10930 and 50 <= row < 10930):
                            continue
                        values = mask.ReadRaster(col // 2 - 25, row // 2 - 25, 51, 51)
                        if values and quality(values, values[len(values) // 2]):
                            pending[i] = (
                                col,
                                row,
                                values[len(values) // 2],
                                round(sum(v in CLEAR for v in values) / len(values), 4),
                            )
                finally:
                    mask = None
            choice["eligible"] = len(pending)
            if not pending:
                continue
            with cache.fetch(
                choice["visual"],
                "tif",
                check,
                validate=lambda p, e=epsg: grid(p, e, 10),
            ) as (path, info):
                choice["rgb_sha256"] = info["sha256"]
                rgb = grid(path, epsg, 10)
                try:
                    if rgb.GetGeoTransform()[::3] != (x0, y0):
                        raise GeoError("Unaligned Sentinel grids")
                    for i, (col, row, scl, fraction) in pending.items():
                        check()
                        if not any(rgb.ReadRaster(col, row, 1, 1) or b""):
                            continue
                        file = f"sentinel_{i:04d}.tif"
                        chip = gdal.Translate(
                            str(stage / file),
                            rgb,
                            format="GTiff",
                            srcWin=[col - 50, row - 50, 101, 101],
                            creationOptions=["COMPRESS=DEFLATE"],
                        )
                        if not chip:
                            raise OSError("Could not write Sentinel chip")
                        chip = None
                        output[i] = {
                            "rgb_file": file,
                            "scene": choice["scene"],
                            "scl_center": scl,
                            "clear_fraction": fraction,
                        }
                finally:
                    rgb = None
        except GeoError:
            audit["failures"].append(
                {"scene": choice["scene"], "reason": "unavailable or invalid"}
            )
        if len(output) == len(points):
            break
    audit.update(usable=len(output), missing=len(points) - len(output))
    return output, audit
