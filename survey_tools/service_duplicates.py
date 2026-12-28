"""Conservative service matching. No source edits or automatic fuzzy merges."""
import math
import re
from itertools import product

from qgis.core import QgsFeatureRequest

from .geo_entities import values, score
from .geo_import import crs, distance
from .geo_reference import conversion
from .geo_store import GeoError


def bucket(p, radius):
    # An Earth-centred grid avoids discontinuities at longitude +/-180.
    # Radius below the minimum WGS84 curvature radius bounds chord distance.
    lon, lat = map(math.radians, (p.x(), p.y()))
    k = 6300000 / radius
    return (math.floor(k * math.cos(lat) * math.cos(lon)),
            math.floor(k * math.cos(lat) * math.sin(lon)), math.floor(k * math.sin(lat)))


def detect(layer, context, check, options):
    radius = options.get("radius_m", 25)
    if not math.isfinite(radius) or not 0 < radius <= 1000:
        raise GeoError("Use a radius in (0, 1000] m / اختر مسافة موجبة حتى ألف متر")
    fields = layer.fields()
    names = {s.casefold(): s for s in fields.names()}
    automatic = not options.get("id")
    mapping = {}
    for key, default in (("id", "osm_ref"), ("name", "name"), ("category", "category"),
                         ("phone", "phone"), ("address", "address")):
        field = options.get(key) or names.get(default)
        if field:
            idx = fields.indexOf(field)
            if (idx < 0 or idx in layer.primaryKeyAttributes()
                    or re.fullmatch(r"(?:atlas_)?fid_*|objectid|oid", field, re.I)):
                raise GeoError("Choose a source field / اختر حقلًا أصليًا: " + field)
            mapping[key] = field
    if len(set(mapping.values())) != len(mapping):
        raise GeoError("Use different matching fields / اختر حقولًا مختلفة للمطابقة")

    ref = crs(4326)
    measure = distance(ref, context)
    transform = conversion(layer.crs(), ref, context, {}) if layer.crs() != ref else None
    attrs = [i for i, name in enumerate(fields.names())
             if i not in layer.primaryKeyAttributes() and not re.fullmatch("atlas_fid_*", name, re.I)]
    seen, cells, rows = {}, {}, {}
    omitted, pending = set(), set()
    examples = []
    pairs = 0
    # The first stable input FID represents identical records. Group comparisons
    # are against representatives, never a transitive fuzzy merge.
    request = QgsFeatureRequest()
    request.addOrderBy("$id")
    for f in layer.getFeatures(request):
        check()
        fid = f.id()
        g = f.geometry()
        source = g.asPoint()
        xy = (source.x(), source.y())
        if transform and (int(g.transform(transform)) or transform.fallbackOperationOccurred()):
            raise GeoError("Cannot transform service coordinates")
        p = g.asPoint()
        row = values(f, mapping, "input")
        key = row.get("id", "")
        if (key.strip().casefold() in ("", "null", "none", "unknown", "n/a", "-1", "0")
                or automatic and not re.fullmatch(r"(node|way|relation)/[1-9][0-9]*", key)):
            key = ""
            row.pop("id", None)
        same = seen.get(key, []) if key else []
        signature = tuple((type(f[i]), str(f[i])) for i in attrs) if key else None
        copy = next((other for other in same
                     if rows[other][2] == xy and rows[other][3] == signature), None)
        if copy is not None:
            omitted.add(fid)
            if len(examples) < 5000:
                examples.append(dict(action="count_once", first=copy, second=fid,
                                     reasons=["shared source ID, coordinates and attributes"]))
            continue

        cell = bucket(p, radius)
        hits = set(same)
        for delta in product((-1, 0, 1), repeat=3):
            hits.update(cells.get(tuple(a+b for a, b in zip(cell, delta)), ()))
        for other in sorted(hits):
            check()
            prior, q, place, _ = rows[other]
            metres = measure.measureLine(p, q)
            shared = key and key == prior.get("id")
            if not shared and metres > radius:
                continue
            result = score(row, prior, metres, xy == place, {"radius_m": radius})
            if not shared and (result["status"] == "distinct feature" or
                               (result["status"] == "insufficient information" and xy != place)):
                continue
            pending.update((other, fid))
            pairs += 1
            if len(examples) < 5000:
                examples.append(dict(action="review", first=other, second=fid,
                                     metres=round(metres, 3), reasons=result["reasons"]))
        if key:
            seen.setdefault(key, []).append(fid)
        cells.setdefault(cell, []).append(fid)
        rows[fid] = (row, p, xy, signature)
    audit = dict(input_rows=len(rows)+len(omitted), retained=len(rows), counted_once=len(omitted),
                 review_pairs=pairs, review_fids=sorted(pending), excluded_fids=sorted(omitted),
                 radius_m=radius, fields=mapping, examples=examples,
                 examples_truncated=pairs+len(omitted) > len(examples))
    return omitted, pending, audit
