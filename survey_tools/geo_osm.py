"""OSM XML and regional PBF share one GDAL streaming decoder."""

import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from .geo_catalog import bounds, filters
from .geo_store import GeoError
from .geo_budget import budget


CONTROL = re.compile(r"[\x00-\x1f]")


def objects(path, o, check):
    from osgeo import gdal

    pairs = filters(o)
    if int(gdal.VersionInfo()) < 3070000:
        raise GeoError("OSM JSON tags require GDAL 3.7+")
    with TemporaryDirectory() as tmp:
        config = Path(tmp) / "osm.ini"
        layers = (
            "points",
            "lines",
            "multipolygons",
            "multilinestrings",
            "other_relations",
        )
        config.write_text(
            ("[general]\n" if int(gdal.VersionInfo()) >= 3100000 else "")
            + "closed_ways_are_polygons=building,amenity,leisure,natural,tourism,landuse,public_transport=platform,area=yes\ntags_format=json\n"
            + "".join(f"[{name}]\nosm_id=yes\nall_tags=yes\n" for name in layers),
            encoding="ascii",
        )
        ds = gdal.OpenEx(
            str(path),
            gdal.OF_VECTOR,
            allowed_drivers=["OSM"],
            open_options=[
                "CONFIG_FILE=" + str(config),
                "INTERLEAVED_READING=YES",
                f"MAX_TMPFILE_SIZE={max(4, budget(o)[0] // 4)}",
            ],
        )
        if ds is None:
            raise GeoError("Invalid OSM dataset")
        try:
            for i in range(ds.GetLayerCount()):
                layer = ds.GetLayer(i)
                if layer.GetLayerDefn().GetFieldIndex("all_tags") < 0:
                    raise GeoError("OSM tag fields unavailable")
                # Apply a coarse key filter in GDAL. A node extent filter would truncate ways.
                condition = " OR ".join(
                    f"all_tags LIKE '%{k}%'" for k in sorted({k for k, v in pairs})
                )
                if layer.SetAttributeFilter(condition) != 0:
                    raise GeoError("OSM attribute filter failed")
            gdal.ErrorReset()
            while True:
                check()
                f, layer = ds.GetNextFeature()
                if f is None:
                    if gdal.GetLastErrorType() >= gdal.CE_Failure:
                        raise GeoError("OSM decoding failed")
                    break
                raw = f.GetField("all_tags")
                if not raw:
                    continue
                # GDAL may emit literal newlines in tag values. Preserve the
                # text but always serialize valid JSON into exported fields.
                if CONTROL.search(raw):
                    tags = json.loads(raw, strict=False)
                    raw = json.dumps(tags, ensure_ascii=False)
                else:
                    tags = json.loads(raw)
                match = [k for k, v in pairs if tags.get(k) and (not v or tags[k] == v)]
                if not match:
                    continue
                name = layer.GetName()
                kind = (
                    "node"
                    if name == "points"
                    else "way"
                    if name == "lines"
                    else "relation"
                )
                key = f.GetField("osm_id")
                if name == "multipolygons" and f.GetField("osm_way_id"):
                    kind, key = "way", f.GetField("osm_way_id")
                geom = f.GetGeometryRef()
                if not key or geom is None:
                    raise GeoError("Missing OSM geometry or ID")
                yield kind + "/" + str(key), tags, raw, bytes(geom.ExportToWkb())
        finally:
            f = layer = ds = None


def collect(paths, o, check):
    from qgis.core import QgsGeometry, QgsRectangle

    layers = {}
    boxes = []
    if "bbox" in o:
        w, s, e, n = bounds(o["bbox"])
        boxes = [
            QgsGeometry.fromRect(QgsRectangle(left, s, right, n))
            for left, right in ([(w, e)] if w < e else [(w, 180), (-180, e)])
        ]
    from .geo_budget import identities

    with identities(o) as seen:
        return _collect(paths, o, check, layers, boxes, seen)


def _collect(paths, o, check, layers, boxes, seen):
    from qgis.core import QgsGeometry, QgsVectorLayer, QgsFeature

    duplicate = 0
    for path in paths:
        for key, tags, raw, wkb in objects(path, o, check):
            g = QgsGeometry()
            g.fromWkb(wkb)
            if g.isEmpty():
                raise GeoError("Empty OSM geometry")
            if boxes and not any(g.intersects(box) for box in boxes):
                continue
            if seen(key):
                duplicate += 1
                continue
            family = {0: "Point", 1: "MultiLineString", 2: "MultiPolygon"}.get(
                int(g.type()), "GeometryCollection"
            )
            if family not in layers:
                layer = QgsVectorLayer(
                    family
                    + "?crs=EPSG:4326&field=osm_ref:string&field=name:string(0)&field=category:string(0)&field=tags:string(0)",
                    family,
                    "memory",
                )
                if not layer.isValid():
                    raise GeoError("Unsupported OSM geometry family")
                if family == "GeometryCollection":
                    # Some memory providers parse this URI as a non-spatial table.
                    from qgis.core import QgsCoordinateReferenceSystem
                    layer.setCrs(QgsCoordinateReferenceSystem("EPSG:4326"))
                layers[family] = layer
            layer = layers[family]
            if family.startswith("Multi") and not g.isMultipart():
                g.convertToMultiType()
            f = QgsFeature(layer.fields())
            f.setGeometry(g)
            f.setAttributes(
                [
                    key,
                    tags.get("name"),
                    next(
                        tags[k]
                        for k, v in filters(o)
                        if tags.get(k) and (not v or tags[k] == v)
                    ),
                    raw,
                ]
            )
            if not layer.dataProvider().addFeature(f):
                raise GeoError("Cannot retain OSM geometry or attributes")
    for layer in layers.values():
        layer.updateExtents()
    return layers, duplicate


def representatives(layers, check):
    """A derived point for each valid object. Keep originals alongside this view."""
    from qgis.core import QgsFeature, QgsVectorLayer

    result = QgsVectorLayer(
        "Point?crs=EPSG:4326&field=osm_ref:string&field=category:string&field=name:string(0)",
        "Sites",
        "memory",
    )
    excluded = []
    for layer in layers.values():
        for feature in layer.getFeatures():
            check()
            g = feature.geometry()
            if g.isEmpty() or not g.isGeosValid():
                excluded.append(feature["osm_ref"])
                continue
            location = g if g.type() == 0 else g.pointOnSurface()
            if location.isEmpty():
                raise GeoError("Cannot locate OSM object")
            site = QgsFeature(result.fields())
            site.setAttributes([feature[k] for k in ("osm_ref", "category", "name")])
            site.setGeometry(location)
            if not result.dataProvider().addFeature(site):
                raise GeoError("Cannot write site")
    result.updateExtents()
    return result, excluded
