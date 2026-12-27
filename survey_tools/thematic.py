"""Phase 4C.1 planning only. Inspect one completed 4B layer without editing it."""
import json
import math
from pathlib import Path

from qgis.core import QgsCoordinateReferenceSystem, QgsVariantUtils, QgsWkbTypes
from .geo_store import GeoError, filehash
from .geo_import import vector

METHODS = ("auto", "points", "linear", "boundaries", "categorized",
           "graduated", "proportional", "choropleth", "raster", "terrain")
ROLES = ("unspecified", "category", "count", "rate", "density", "measurement")


def read(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 32 * 1024**2:
        raise GeoError("Missing or oversized 4B receipt")
    return json.loads(path.read_bytes())


def audit_selection(root, meta):
    rows = read(root / "selection.json")["regions"]
    if not rows:
        raise GeoError("Empty selection")
    keys = []
    for r in rows:
        ref = [r[k] for k in ("provider", "iso", "level", "version", "id")]
        keys.append(ref)
        link = r.get("parent_review") or {}
        if r.get("invalid") or r.get("candidate") or link.get("status") == "reject":
            raise GeoError("Unresolved boundary or rejected hierarchy")
        if link and (link.get("child") != ref or link.get("status") != "accept"
                     or not link.get("evidence")):
            raise GeoError("Inconsistent parent approval")
        if r.get("relation") == "spatial" and not link:
            raise GeoError("Review spatial parent first")
        if r["level"] == "drawn":
            raise GeoError("Custom drawings require independent boundary review")
    if meta.get("regions") != keys:
        raise GeoError("Selection differs from layer receipt")
    return keys


def count_field(field, wkb):
    import re
    return (QgsWkbTypes.flatType(wkb) != QgsWkbTypes.MultiPoint
            and not re.search(r"(^|_)(fid|id|identifier|code)($|_)", field, re.I))


def intensity_field(field):
    import re
    return not re.search(r"(^|_)(fid|id|code|count|identifier|total)($|_)", field, re.I)


def inspect_vector(path, meta, part, field, role, check):
    layer = vector(path, {}, check)
    ref = layer.crs()
    if not ref.isValid() or ref != QgsCoordinateReferenceSystem(meta["crs"]):
        raise GeoError("Missing or inconsistent CRS")
    if QgsWkbTypes.hasZ(layer.wkbType()) or (hasattr(ref, "verticalCrs") and ref.verticalCrs().isValid()):
        raise GeoError("Height-bearing layers require separate review")
    family = {0: "points", 1: "linear", 2: "boundaries"}.get(int(layer.geometryType()))
    if not family or QgsWkbTypes.displayString(layer.wkbType()) != meta["geometry"]:
        raise GeoError("Unsupported or inconsistent geometry")
    fields = {f.name(): f.typeName() for f in layer.fields()}
    if field and field not in fields:
        raise GeoError("Unknown field")
    numeric = role in ("count", "rate", "density", "measurement")
    if role != "unspecified" and not field:
        raise GeoError("Select an attribute for the declared role")
    if numeric and not layer.fields().field(field).isNumeric():
        raise GeoError("Numeric field required")
    count = missing = 0
    lo = hi = None
    values = set()
    for f in layer.getFeatures():
        check()
        g = f.geometry()
        if (g.isEmpty() or not g.boundingBox().isFinite() or not g.isGeosValid()
                or g.type() != layer.geometryType()):
            raise GeoError("Invalid geometry in input")
        count += 1
        if not field:
            continue
        value = f[field]
        if QgsVariantUtils.isNull(value) or not str(value).strip():
            missing += 1
            continue
        if len(values) <= 32:
            values.add(str(value))
        if numeric:
            if not math.isfinite(value) or (role in ("count", "density") and value < 0):
                raise GeoError("Invalid quantitative value")
            if role == "count" and int(value) != value:
                raise GeoError("Expected whole counts")
            lo = value if lo is None else min(lo, value)
            hi = value if hi is None else max(hi, value)
    if not count or count != part["count"] or count != meta["quality"]["written"]:
        raise GeoError("Empty layer or inconsistent feature count")
    if field and missing == count:
        raise GeoError("Field contains no usable values")
    options = [family]
    if role == "category" and 1 < len(values) <= 32:
        options.insert(0, "categorized")
    if numeric and lo != hi:
        options.insert(0, "graduated")
        if role == "count" and family != "linear" and count_field(field, layer.wkbType()):
            options.insert(0, "proportional")
        if role in ("rate", "density") and family == "boundaries" and intensity_field(field):
            options.insert(0, "choropleth")
    return options, dict(crs=meta["crs"], geometry=meta["geometry"], fields=fields,
                         count=count, missing=missing, minimum=lo, maximum=hi)


def plan(source, field="", role="unspecified", method="auto", check=lambda: None):
    check()
    path = Path(source)
    folder = path.parent
    root = folder.parent
    raster = path.name == "data.tif"
    if (path.name not in ("data.gpkg", "data.tif") or not path.is_file()
            or path.is_symlink() or folder.is_symlink() or root.is_symlink()
            or (root / "complete").is_symlink()):
        raise GeoError("Select a completed 4B data.gpkg or data.tif")
    if role not in ROLES or method not in METHODS:
        raise GeoError("Unknown role or map type")
    summary = read(root / "complete/summary.json")
    matches = [p for p in summary if p["name"] == folder.name]
    if len(matches) != 1:
        raise GeoError("Missing or ambiguous summary entry")
    part = matches[0]
    meta = read(folder / "metadata.json")
    stamp = filehash(path, check)
    if stamp != meta["sha256"] or stamp != (part["quality"] if raster else part)["sha256"]:
        raise GeoError("Layer checksum changed")
    if not meta.get("sources"):
        raise GeoError("Missing source information")
    coverage = read(root / "coverage/metadata.json")
    regions = audit_selection(root, coverage)
    if not raster and meta.get("regions") != regions:
        raise GeoError("Layer and coverage refer to different regions")
    boundary = root / "coverage/data.gpkg"
    if folder.name != "coverage":
        if boundary.is_symlink() or boundary.parent.is_symlink() or not boundary.is_file():
            raise GeoError("Missing boundary layer")
        if filehash(boundary, check) != coverage["sha256"]:
            raise GeoError("Boundary checksum changed")
    warnings = list(meta.get("warnings", []))
    if raster:
        from .geo_grid import open_grid, stats
        if field or role != "unspecified" or folder.name != "raster":
            raise GeoError("Raster planning uses the recorded product only")
        q = meta["quality"]
        ds = open_grid(path)
        if (q != part["quality"] or [ds.RasterXSize, ds.RasterYSize] != [q["width"], q["height"]]
                or ds.GetSpatialRef().ExportToWkt() != q["crs"]
                or list(ds.GetGeoTransform()) != q["transform"]):
            raise GeoError("Raster grid differs from receipt")
        details = stats(ds, check, dict(product=q["product"]))
        if any(not b["valid"] for b in details["bands"]):
            raise GeoError("Empty raster band")
        details.update(product=q["product"], crs=q["crs"])
        options = ["terrain", "raster"] if q["product"] == "elevation" else ["raster"]
    else:
        if meta["operation"] != folder.name or part["invalid"] or part["excluded"]:
            raise GeoError("Review invalid or excluded features first")
        options, details = inspect_vector(path, meta, part, field, role, check)
        if details["missing"]:
            warnings.append("Missing values must remain unclassified")
    reasons = dict(points="Requires points", linear="Requires lines", boundaries="Requires polygons",
                   categorized="Requires a category with 2–32 distinct values",
                   graduated="Requires a varying quantitative attribute",
                   proportional="Use varying counts on single points or polygons, excluding identifiers / اختر أعدادًا متغيرة لنقاط مفردة أو مضلعات دون المعرّفات",
                   choropleth="Use a varying polygon rate or density, excluding IDs and totals / اختر معدلًا أو كثافة متغيرة دون الأكواد والمجاميع",
                   raster="Requires a raster", terrain="Requires a DEM")
    excluded = {k: v for k, v in reasons.items() if k not in options}
    if method in excluded:
        raise GeoError(excluded[method])
    check()
    if filehash(path, check) != stamp:
        raise GeoError("Layer changed during analysis")
    return dict(schema="thematic/1", layer=folder.name, sha256=stamp, regions=regions,
                field=field, role=role, selected=options[0] if method == "auto" else method,
                eligible=options, excluded=excluded, audit=details, sources=meta["sources"],
                warnings=warnings, redistribution_cleared=False)
