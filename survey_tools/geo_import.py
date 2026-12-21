"""Worker-owned source readers and a streaming GeoPackage audit sink."""

import csv
import hashlib
import math
import re
import unicodedata
from collections import Counter
from qgis.core import (
    QgsVectorLayer,
    QgsVectorFileWriter,
    QgsFeature,
    QgsGeometry,
    QgsPointXY,
    QgsCoordinateReferenceSystem,
    QgsDistanceArea,
    QgsField,
    QgsFields,
    QgsVariantUtils,
    QgsWkbTypes,
    QgsRectangle,
    Qgis,
)
from qgis.PyQt.QtCore import QMetaType
from osgeo import gdal
from .geo_catalog import recommend
from .geo_store import GeoError, filehash, extract

FORMATS = {
    ".blob": ["GeoJSON"],
    ".geojson": ["GeoJSON"],
    ".json": ["GeoJSON"],
    ".shp": ["ESRI Shapefile"],
    ".gpkg": ["GPKG"],
    ".fgb": ["FlatGeobuf"],
    ".kml": ["KML"],
    ".csv": ["CSV"],
    ".xlsx": ["XLSX"],
    ".tif": ["GTiff"],
    ".tiff": ["GTiff"],
}


def crs(epsg):
    if type(epsg) != int or not 0 < epsg < 1000000:
        raise GeoError("Expected EPSG number")
    ref = QgsCoordinateReferenceSystem.fromEpsgId(epsg)
    if not ref.isValid() or not (
        ref.isGeographic() or ref.type() == Qgis.CrsType.Projected
    ):
        raise GeoError("Invalid horizontal CRS")
    return ref


def select_file(path, folder, o, check):
    if path.suffix.lower() == ".zip" or o.get("archive"):
        extract(path, folder, check, o.get("expanded_mb", 512) * 1024**2)
        files = [
            p
            for p in folder.rglob("*")
            if p.suffix.lower() in FORMATS
            and (not o.get("member") or p.relative_to(folder).as_posix() == o["member"])
        ]
        if len(files) != 1:
            raise GeoError("Specify one exact archive member")
        path = files[0]
    return path


class CsvPoints:
    """One-pass feature iterator for the audit sink. Preserve identifiers as text."""

    def __init__(self, path, o, check):
        self.path = path
        self.ref = crs(o.get("source_epsg"))
        self.check = check
        with path.open("rb") as stream:
            prefix = stream.read(4)
        self.encoding = o.get(
            "encoding",
            "utf-16" if prefix.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig",
        )
        with path.open(encoding=self.encoding, newline="") as stream:
            header = next(csv.reader(stream, strict=True), [])
        xy = [o.get("x", "x"), o.get("y", "y")]
        if (
            not all(k in header for k in xy)
            or xy[0] == xy[1]
            or len(set(s.casefold() for s in header)) != len(header)
            or not all(s.strip() for s in header)
        ):
            raise GeoError("Check CSV fields")
        self.indexes = list(map(header.index, xy))
        self.columns = QgsFields()
        for name in header:
            if not self.columns.append(QgsField(name, QMetaType.Type.QString)):
                raise GeoError("Invalid field names")

    def getFeatures(self):
        with self.path.open(encoding=self.encoding, newline="") as stream:
            rows = csv.reader(stream, strict=True)
            if next(rows, []) != self.columns.names():
                raise GeoError("Source changed")
            for row in rows:
                self.check()
                if len(row) != len(self.columns):
                    raise GeoError(f"CSV column count at line {rows.line_num}")
                try:
                    x, y = (float(row[i]) for i in self.indexes)
                except ValueError:
                    raise GeoError(
                        f"Invalid coordinates at line {rows.line_num}"
                    ) from None
                if (
                    not math.isfinite(x)
                    or not math.isfinite(y)
                    or self.ref.isGeographic()
                    and (abs(x) > 180 or abs(y) > 90)
                ):
                    raise GeoError(f"Out of bounds at line {rows.line_num}")
                feature = QgsFeature(self.columns)
                feature.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(x, y)))
                feature.setAttributes(row)
                yield feature

    def fields(self):
        return self.columns

    def geometryType(self):
        return Qgis.GeometryType.Point

    def wkbType(self):
        return Qgis.WkbType.Point

    def crs(self):
        return self.ref

    def setCrs(self, ref):
        self.ref = ref


def vector(path, o, check):
    if not path.is_file():
        raise GeoError("Choose a regular vector file")
    ext = path.suffix.lower()
    if ext == ".csv":
        return CsvPoints(path, o, check)
    if ext not in FORMATS or ext in (".tif", ".tiff") or "|" in str(path):
        raise GeoError("Unsupported vector file")
    if ext == ".kml":
        with path.open("rb") as stream:
            tail = b""
            while block := stream.read(65536):
                check()
                data = (tail + block).lower()
                if any(
                    token in data
                    for token in [
                        b"<!doctype",
                        b"<!entity",
                        b"networklink",
                        b"<href",
                        b"\x00",
                    ]
                ):
                    raise GeoError("External or unsupported KML")
                tail = data[-48:]
    ds = gdal.OpenEx(str(path), gdal.OF_VECTOR, allowed_drivers=FORMATS[ext])
    if not ds:
        raise GeoError("Invalid vector dataset")
    names = [ds.GetLayer(i).GetName() for i in range(ds.GetLayerCount())]
    name = o.get("layer", names[0] if len(names) == 1 else None)
    if name not in names or "|" in name:
        raise GeoError("Select a valid layer name")
    index = names.index(name)
    reference = bool(ds.GetLayer(index).GetSpatialRef())
    ds = None
    options = QgsVectorLayer.LayerOptions()
    options.skipCrsValidation = True
    options.loadDefaultStyle = False
    layer = QgsVectorLayer(str(path) + f"|layerid={index}", name, "ogr", options)
    if not layer.isValid():
        raise GeoError("OGR failed to open layer")
    if ext == ".shp" and o.get("encoding"):
        layer.setProviderEncoding(o["encoding"])
    if not reference:
        layer.setCrs(QgsCoordinateReferenceSystem())
    return layer


def raster(path, folder, meta, o, check):
    if "target_epsg" in o or "source_epsg" in o:
        raise GeoError("Explicit raster warp required")
    ds = gdal.OpenEx(str(path), gdal.OF_RASTER, allowed_drivers=["GTiff"])
    if not ds or not ds.RasterCount or not ds.GetSpatialRef():
        raise GeoError("GeoTIFF or CRS missing")
    ref = ds.GetSpatialRef()
    gt = ds.GetGeoTransform(can_return_null=True)
    if not gt:
        raise GeoError("Missing raster transform")
    x, y = ds.RasterXSize, ds.RasterYSize
    corners = [gdal.ApplyGeoTransform(gt, i, j) for i in (0, x) for j in (0, y)]
    meta.update(
        width=x,
        height=y,
        bands=ds.RasterCount,
        crs=ref.GetName(),
        original_crs=ref.ExportToWkt(),
        extent=[
            min(p[0] for p in corners),
            min(p[1] for p in corners),
            max(p[0] for p in corners),
            max(p[1] for p in corners),
        ],
        resolution_native=[math.hypot(gt[1], gt[4]), math.hypot(gt[2], gt[5])],
        layout=ds.GetMetadataItem("LAYOUT", "IMAGE_STRUCTURE") or "GTiff",
        quality="header and georeferencing only",
    )
    ds = None
    with path.open("rb") as src, (folder / "data.tif").open("xb") as out:
        while block := src.read(1024**2):
            check()
            out.write(block)
    meta["sha256"] = filehash(folder / "data.tif", check)


def fields_for(layer, normalize):
    fields = QgsFields()
    for field in layer.fields():
        name = field.name()
        if normalize:
            name = re.sub(r"\W+", "_", unicodedata.normalize("NFC", name).strip())
        if not name or name.casefold() in {s.casefold() for s in fields.names()}:
            raise GeoError("Ambiguous normalized fields")
        copy = QgsField(field)
        copy.setName(name)
        fields.append(copy)
    return fields


def distance(ref, context):
    measure = QgsDistanceArea()
    measure.setSourceCrs(ref, context)
    if not measure.setEllipsoid(ref.ellipsoidAcronym()):
        raise GeoError("CRS ellipsoid unavailable")
    return measure


def quality(*args, profile=None, **kwargs):
    from .geo_budget import identities

    with identities(profile or {}) as seen:
        return _audit(*args, seen=seen, **kwargs)


def _audit(
    layer,
    check,
    required=(),
    writer=None,
    convert=None,
    repair=False,
    select=None,
    multi=False,
    split=False,
    *,
    seen,
):
    names = layer.fields().names()
    missing = Counter()
    stats = Counter(
        total=0,
        valid=0,
        invalid=0,
        empty=0,
        duplicates=0,
        duplicate_geometry=0,
        repaired=0,
        written=0,
    )

    extent = QgsRectangle()
    geographic = layer.crs().isGeographic()
    for f in layer.getFeatures():
        check()
        if select and not select(f):
            continue
        stats["total"] += 1
        for k in required:
            if k not in names or QgsVariantUtils.isNull(f[k]) or not str(f[k]).strip():
                missing[k] += 1
        g = f.geometry()
        if g.isEmpty():
            stats["empty"] += 1
        else:
            if g.type() != layer.geometryType():
                raise GeoError("Mixed geometry types")
            box = g.boundingBox()
            if (
                not box.isFinite()
                or geographic
                and (
                    box.xMinimum() < -180
                    or box.xMaximum() > 180
                    or box.yMinimum() < -90
                    or box.yMaximum() > 90
                )
            ):
                raise GeoError("Coordinate outside CRS domain")
            if not g.isGeosValid():
                stats["invalid"] += 1
                if repair:
                    if QgsWkbTypes.hasZ(g.wkbType()) or QgsWkbTypes.hasM(g.wkbType()):
                        raise GeoError("Unsafe dimensional repair")
                    fixed = g.makeValid()
                    if (
                        fixed.isEmpty()
                        or fixed.wkbType() != g.wkbType()
                        or not fixed.isGeosValid()
                    ):
                        raise GeoError("Unsafe geometry repair")
                    g = fixed
                    stats["repaired"] += 1
            else:
                stats["valid"] += 1
            h = hashlib.sha256(bytes(g.asWkb()))
            if seen(b"g" + h.digest()):
                stats["duplicate_geometry"] += 1

            h.update(repr(f.attributes()).encode())
            if seen(b"r" + h.digest()):
                stats["duplicates"] += 1

            if split:
                from .geo_spatial import wrapped

                g = wrapped(g)
            if multi and not g.isMultipart() and not g.convertToMultiType():
                raise GeoError("Cannot promote geometry")
            if convert:
                if not g.isGeosValid():
                    raise GeoError("Validate geometries before transformation")
                if (
                    g.transform(convert) != Qgis.GeometryOperationResult.Success
                    or convert.fallbackOperationOccurred()
                    or g.isEmpty()
                    or not g.boundingBox().isFinite()
                    or not g.isGeosValid()
                ):
                    raise GeoError("Invalid transformed geometry")
            extent.combineExtentWith(g.boundingBox())
        if writer:
            f.setGeometry(g)
            if not writer.addFeature(f):
                raise GeoError("GeoPackage feature write failed")
            stats["written"] += 1
    if (
        select is None
        and hasattr(layer, "featureCount")
        and layer.featureCount() >= 0
        and layer.featureCount() != stats["total"]
    ):
        raise GeoError("Source feature count mismatch")
    return dict(
        stats,
        missing=dict(missing),
        crs_valid=layer.crs().isValid(),
        extent=None
        if not stats["total"] - stats["empty"]
        else [
            extent.xMinimum(),
            extent.yMinimum(),
            extent.xMaximum(),
            extent.yMaximum(),
        ],
    )


def save(layer, folder, o, meta, context, check, stem="data", select=None):
    meta["vertical_status"] = (
        "Z retained without a verified vertical datum"
        if QgsWkbTypes.hasZ(layer.wkbType())
        else "2D"
    )
    meta["original_crs"] = layer.crs().authid() or layer.crs().toWkt() or None
    if "source_epsg" in o:
        layer.setCrs(crs(o["source_epsg"]))
        meta["assigned_crs"] = layer.crs().authid()
    if not layer.crs().isValid():
        raise GeoError("Missing CRS. Explicit source EPSG required")
    target = crs(o["target_epsg"]) if "target_epsg" in o else layer.crs()
    convert = None
    if target != layer.crs():
        from .geo_reference import conversion

        convert = conversion(layer.crs(), target, context, meta)
        convert.setAllowFallbackTransforms(False)
        if not convert.isValid():
            raise GeoError("Missing coordinate operation")
    fields = fields_for(layer, o.get("normalize"))
    path = folder / (stem + ".gpkg")
    opts = QgsVectorFileWriter.SaveVectorOptions()
    opts.driverName = "GPKG"
    opts.layerName = "result"
    fid = "atlas_fid"
    while fid.casefold() in [name.casefold() for name in fields.names()]:
        fid += "_"
    opts.layerOptions = ["FID=" + fid, "SPATIAL_INDEX=YES"]
    split = o.get("split_dateline", False)
    if split and layer.crs().authid() != "EPSG:4326":
        raise GeoError("Date line splitting requires WGS84")
    multi = layer.geometryType() in (1, 2)
    wkb = QgsWkbTypes.multiType(layer.wkbType()) if multi else layer.wkbType()
    writer = QgsVectorFileWriter.create(str(path), fields, wkb, target, context, opts)
    if writer.hasError():
        raise GeoError("Cannot create GeoPackage")
    try:
        stats = quality(
            layer,
            check,
            o.get("required", []),
            writer,
            convert,
            o.get("repair", False),
            select,
            multi,
            split,
            profile=o,
        )
        if not writer.flushBuffer():
            raise GeoError("GeoPackage flush failed")
    finally:
        del writer
    ds = gdal.OpenEx(str(path), gdal.OF_VECTOR, allowed_drivers=["GPKG"])
    if not ds or ds.GetLayer(0).GetFeatureCount() != stats["written"]:
        raise GeoError("Feature count mismatch")
    ds = None
    meta.update(
        crs=target.authid() or target.toWkt(),
        geometry=QgsWkbTypes.displayString(wkb),
        quality=stats,
        fields=dict(zip(layer.fields().names(), fields.names())),
        sha256=filehash(path, check),
    )
    if stats["extent"] and target.authid() == "EPSG:4326":
        box = stats["extent"]
        if box[0] < box[2] and box[1] < box[3]:
            meta.update(distance_crs=recommend(box), area_crs=recommend(box, "area"))
    if not stats["total"]:
        meta["outcome"] = "no matching features"
    if stats["invalid"] > stats["repaired"] or stats["empty"]:
        meta["outcome"] = "invalid geometries retained for review"
    return stats


def spreadsheet(path, folder, options, check):
    """Read bounded, static XY worksheet values without executing workbook logic."""
    from zipfile import ZipFile

    with ZipFile(path) as archive:
        entries = archive.infolist()
        if len(entries) > 1024 or sum(i.file_size for i in entries) > 32 * 1024**2:
            raise GeoError("Use CSV for large workbooks")
        for entry in entries:
            check()
            if (
                entry.flag_bits & 1
                or ".." in entry.filename.split("/")
                or entry.filename.startswith(("/", "\\"))
            ):
                raise GeoError("Unsafe workbook member")
            if entry.filename.endswith((".xml", ".rels")):
                raw = archive.read(entry)
                if (
                    b"<!DOCTYPE" in raw
                    or b"<!ENTITY" in raw
                    or b'TargetMode="External"' in raw
                ):
                    raise GeoError("Use standalone worksheet values")
    ds = gdal.OpenEx(str(path), gdal.OF_VECTOR, allowed_drivers=["XLSX"])
    if not ds:
        raise GeoError("Convert to XY CSV if GDAL lacks XLSX support")
    layer = (
        ds.GetLayerByName(options["layer"])
        if "layer" in options
        else ds.GetLayer(0)
        if ds.GetLayerCount() == 1
        else None
    )
    if layer is None:
        raise GeoError("Specify a worksheet by name")
    output = folder / "worksheet.csv"
    with output.open("x", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow([field.GetName() for field in layer.schema])
        for feature in layer:
            check()
            writer.writerow(
                [feature.GetFieldAsString(i) for i in range(feature.GetFieldCount())]
            )
    return output
