"""Single-band analytical grids. Process bounded blocks, never interpolate totals."""

from pathlib import Path
from tempfile import TemporaryDirectory
import math
import numpy as np
from osgeo import gdal, ogr, osr
from .geo_catalog import specialized, bounds
from .geo_store import GeoError, filehash
from .geo_budget import budget, copy
from .geo_resume import space


def tiles(key, o):
    if not o.get("bbox") or key == "worldpop":
        return [specialized(key, o)]
    w, s, e, n = bounds(o["bbox"])
    if w > e:
        raise GeoError("Use two non-wrapping raster requests")
    size = 3 if key == "cover" else 1
    xs = range(math.floor(w / size) * size, math.ceil(e / size) * size, size)
    ys = range(math.floor(s / size) * size, math.ceil(n / size) * size, size)
    if len(xs) * len(ys) > 9:
        raise GeoError("Maximum nine tiles")
    return [specialized(key, dict(o, lon=x, lat=y)) for x in xs for y in ys]


def stats(ds, check, o):
    kind = o["product"]
    mode = o.get("validation", "full")
    if mode not in ("full", "sample"):
        raise GeoError("Invalid validation mode")
    mb, n = budget(o)
    n = min(1024, n, int(math.sqrt(mb * 1024**2 / 128)))
    report = []
    for number in range(1, ds.RasterCount + 1):
        band = ds.GetRasterBand(number)
        null = band.GetNoDataValue()
        minimum = maximum = None
        total = 0.0
        count = missing = 0
        classes = set()
        size = ds.RasterXSize, ds.RasterYSize

        def steps(dim):
            values = range(0, dim, n)
            return (
                sorted(set([values[0], values[len(values) // 2], values[-1]]))
                if mode == "sample"
                else values
            )

        for y in steps(size[1]):
            for x in steps(size[0]):
                check()
                args = x, y, min(n, size[0] - x), min(n, size[1] - y)
                data = band.ReadAsArray(*args)
                mask = band.GetMaskBand().ReadAsArray(*args)
                if data is None or mask is None or np.iscomplexobj(data):
                    raise GeoError("Invalid raster block")
                valid = data[mask != 0]
                missing += data.size - valid.size
                if not valid.size:
                    continue
                if not np.isfinite(valid).all():
                    raise GeoError("Nonfinite raster value")
                lo, hi = float(valid.min()), float(valid.max())
                if kind in ("count", "density") and lo < 0:
                    raise GeoError("Negative population")
                minimum = lo if minimum is None else min(minimum, lo)
                maximum = hi if maximum is None else max(maximum, hi)
                if kind == "category":
                    classes.update(np.unique(valid).tolist())
                    if len(classes) > 1024:
                        raise GeoError("Check category domain")
                count += int(valid.size)
                total += float(valid.sum(dtype=np.float64))
        item = dict(
            valid=count,
            missing=int(missing),
            nodata=null if null is None or math.isfinite(null) else str(null),
            min=minimum,
            max=maximum,
            mean=total / count if count and kind != "category" else None,
        )
        if kind == "count" and mode == "full":
            item["population"] = total if count else None
        if kind == "category":
            item["classes"] = sorted(classes)
        report.append(item)
    return dict(validation=mode, bands=report)


def open_grid(p):
    ds = gdal.OpenEx(str(p), gdal.OF_RASTER, allowed_drivers=["GTiff"])
    if not ds or not ds.GetSpatialRef() or not ds.RasterCount:
        raise GeoError("GeoTIFF with CRS required")
    gt = ds.GetGeoTransform(can_return_null=True)
    if (
        not gt
        or not all(map(math.isfinite, gt))
        or gt[1] <= 0
        or gt[5] >= 0
        or gt[2]
        or gt[4]
    ):
        raise GeoError("Require north-up georeferenced grid")
    if ds.GetSpatialRef().IsGeographic() and (
        gt[0] < -180.01
        or gt[0] + ds.RasterXSize * gt[1] > 180.01
        or gt[3] > 90.01
        or gt[3] + ds.RasterYSize * gt[5] < -90.01
    ):
        raise GeoError("Invalid geographic extent")
    return ds


def grid(paths, folder, o, check, mask=None, *, include_edges=False):
    """Optional trusted local polygon used for centre-of-pixel zoning."""
    mb, _ = budget(o)
    if not 1 <= len(paths) <= 9:
        raise GeoError("Choose one to nine grids")
    kind = o.get("product", "continuous")
    if kind not in (
        "continuous",
        "elevation",
        "climate",
        "category",
        "count",
        "density",
    ):
        raise GeoError("Unknown grid semantics")
    if kind == "climate" and not all(o.get(k) for k in ("units", "period", "variable")):
        raise GeoError("Specify climate variable, period and units")
    datasets = [open_grid(p) for p in paths]
    first = datasets[0]
    transform = first.GetGeoTransform()
    ref = first.GetSpatialRef()
    nodata = first.GetRasterBand(1).GetNoDataValue()
    for ds in datasets:
        gt = ds.GetGeoTransform()
        if (
            not ref.IsSame(ds.GetSpatialRef())
            or first.RasterCount != ds.RasterCount
            or any(not math.isclose(gt[i], transform[i]) for i in (1, 5))
            or any(
                abs(
                    (gt[j] - transform[j]) / gt[k]
                    - round((gt[j] - transform[j]) / gt[k])
                )
                > 1e-6
                for j, k in ((0, 1), (3, 5))
            )
        ):
            raise GeoError("Mosaic requires matching grids")
        for b in range(1, ds.RasterCount + 1):
            if (
                str(ds.GetRasterBand(b).GetNoDataValue()) != str(nodata)
                or ds.GetRasterBand(b).DataType != first.GetRasterBand(b).DataType
            ):
                raise GeoError("Mixed band metadata")
    method = o.get(
        "resampling", "near" if kind in ("count", "category") else "bilinear"
    )
    if (
        method not in ("near", "bilinear", "cubic", "average", "mode")
        or kind == "category"
        and method not in ("near", "mode")
    ):
        raise GeoError("Unsafe resampling")
    if kind == "count" and (
        len(paths) > 1 or method != "near" or "resolution" in o or "target_epsg" in o
    ):
        raise GeoError("Aggregate population on its native grid")
    opts = dict(
        format="GTiff",
        creationOptions=["TILED=YES", "COMPRESS=DEFLATE", "BIGTIFF=IF_SAFER"],
        resampleAlg=method,
        warpMemoryLimit=mb / 2,
        multithread=False,
    )
    if nodata is not None:
        opts.update(dstNodata=nodata, srcNodata=nodata)
    if "target_epsg" in o:
        target = osr.SpatialReference()
        if target.ImportFromEPSG(o["target_epsg"]) != 0 or not (
            target.IsProjected() or target.IsGeographic()
        ):
            raise GeoError("Invalid grid CRS")
        opts.update(
            dstSRS=target.ExportToWkt(),
            transformerOptions=["ALLOW_BALLPARK=NO", "ONLY_BEST=YES"],
        )
    if "resolution" in o:
        r = o["resolution"]
        if not 0 < r < 1e8:
            raise GeoError("Invalid pixel size")
        opts.update(xRes=r, yRes=r, targetAlignedPixels=True)
    if "bbox" in o:
        w, s, e, n = bounds(o["bbox"])
        if w >= e:
            raise GeoError("Split raster at date line")
        opts.update(outputBounds=(w, s, e, n), outputBoundsSRS="EPSG:4326")
    if mask:
        if "bbox" in o:
            raise GeoError("Choose a single clip mode")
        if not Path(mask).is_file():
            raise GeoError("Local zone required")
        zone = gdal.OpenEx(
            str(mask),
            gdal.OF_VECTOR,
            allowed_drivers=["GPKG", "GeoJSON", "ESRI Shapefile"],
        )
        if (
            not zone
            or zone.GetLayerCount() != 1
            or not zone.GetLayer(0).GetSpatialRef()
            or zone.GetLayer(0).GetFeatureCount() != 1
        ):
            raise GeoError("One referenced zone required")
        feature = zone.GetLayer(0).GetNextFeature()
        g = feature.GetGeometryRef()
        if (
            not g
            or g.IsEmpty()
            or not g.IsValid()
            or ogr.GT_Flatten(g.GetGeometryType())
            not in (ogr.wkbPolygon, ogr.wkbMultiPolygon)
        ):
            raise GeoError("Invalid zone")
        opts.update(cutlineDSName=str(mask), cropToCutline=True)
    if kind == "count" and (mask or "bbox" in o):
        if mask:
            if not zone.GetLayer(0).GetSpatialRef().IsSame(ref):
                raise GeoError("Use a zone in the native population CRS")
            w, e, s, n = g.GetEnvelope()
            opts.pop("cropToCutline")
        elif ref.GetAuthorityCode(None) != "4326":
            raise GeoError("Use native zone for projected counts")
        x, dx, _, y, _, dy = transform

        # Include only centres inside the requested rectangle.
        def snap(coord, origin, step):
            return origin + math.ceil((coord - origin) / step - 0.5) * step

        opts.pop("outputBoundsSRS", None)
        opts.update(
            outputBounds=(
                snap(w, x, dx),
                snap(s, y, dy),
                snap(e, x, dx),
                snap(n, y, dy),
            ),
            xRes=dx,
            yRes=-dy,
        )
        if include_edges:
            # WorldPop zonal weighting needs every intersecting cell.
            opts["outputBounds"] = (
                x + math.floor((w-x)/dx)*dx, y + math.ceil((s-y)/dy)*dy,
                x + math.ceil((e-x)/dx)*dx, y + math.floor((n-y)/dy)*dy)
        left, bottom, right, top = opts["outputBounds"]
        if left >= right or bottom >= top:
            raise GeoError("No pixel centres in zone envelope")
    out = folder / "data.tif"
    if (
        len(paths) == 1
        and not mask
        and not any(k in o for k in ("resolution", "target_epsg", "bbox"))
    ):
        copy(paths[0], out, check)
    else:
        if nodata is None:
            if first.GetRasterBand(1).DataType in (gdal.GDT_Float32, gdal.GDT_Float64):
                opts.update(dstNodata=float("nan"))
            else:
                raise GeoError("Declare NoData before mosaicking or clipping")
        interrupted = []

        def progress(*args):
            try:
                check()
            except Exception as exc:
                interrupted.append(exc)
                return 0
            return 1

        src = first if len(paths) == 1 else gdal.BuildVRT("", datasets, strict=True)
        if src is None:
            raise GeoError("Mosaic failed")
        preview = gdal.Warp(
            "",
            src,
            options=gdal.WarpOptions(**dict(opts, format="VRT", creationOptions=[])),
        )
        if preview is None:
            raise GeoError("Invalid target grid")
        cells = preview.RasterXSize * preview.RasterYSize * preview.RasterCount
        preview = None
        if cells > 2000000000:
            raise GeoError("Tile output into smaller requests")
        space(out, cells * 8)
        try:
            result = gdal.Warp(str(out), src, callback=progress, **opts)
        finally:
            if interrupted:
                raise interrupted[0]
        if result is None:
            raise GeoError("Raster processing failed")
        result.FlushCache()
        result = None
    ds = open_grid(out)
    result = stats(ds, check, dict(o, product=kind))
    result.update(
        width=ds.RasterXSize,
        height=ds.RasterYSize,
        crs=ds.GetSpatialRef().ExportToWkt(),
        transform=ds.GetGeoTransform(),
        original_crs=ref.ExportToWkt(),
        sha256=filehash(out, check),
        product=kind,
        resampling=method,
        zone=bool(mask),
    )
    return result


def remote(cache, key, folder, o, meta, check, progress):
    with TemporaryDirectory() as tmp:
        paths = []
        meta["tiles"] = []
        for url, version in tiles(key, o):
            with cache.fetch(url, "tif", check, progress, version=version) as (
                src,
                receipt,
            ):
                p = Path(tmp) / f"{len(paths)}.tif"
                copy(src, p, check)
                paths.append(p)
                meta["tiles"].append(dict(url=url, receipt=receipt))
                meta.update(version=version, retrieved=receipt["retrieved"])
        kind, units = {
            "worldpop": ("count", "people/cell"),
            "cover": ("category", "ESA class code"),
            "dem": ("elevation", "m (EGM2008 DSM)"),
        }[key]
        if key == "worldpop":
            meta.update(dataset=f"WorldPop population count {version}", url=url)
        meta.update(
            units=units, quality=grid(paths, folder, dict(o, product=kind), check, include_edges=key == "worldpop")
        )
        meta.update(
            {
                k: meta["quality"][k]
                for k in ("sha256", "crs", "original_crs", "width", "height")
            }
        )
