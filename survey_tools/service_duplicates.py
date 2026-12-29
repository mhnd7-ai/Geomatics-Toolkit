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
    # The ID test is independent of spatial similarity. Group identical scoring
    # inputs, but retain each FID and process shared IDs even outside the radius.
    seen, cells, groups = {}, {}, {}
    retained = 0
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
        if key:
            signature = (xy, tuple((type(f[i]), str(f[i])) for i in attrs))
            same = seen.setdefault(key, {})
            copy = same.get(signature)
            if copy is not None:
                omitted.add(fid)
                if len(examples) < 5000:
                    examples.append(dict(action="count_once", first=copy[0], second=fid,
                                         reasons=["shared source ID, coordinates and attributes"]))
                continue

        cell = bucket(p, radius)
        row.pop("id", None)
        identity = (xy, tuple(row.items()))
        # Generate the same ordered audit sample as the pairwise implementation.
        slots = 5000 - len(examples)
        sample = []
        shared = {}
        sampled_ids = set() if slots and key and same else None
        if key:
            for other, group_key in same.values():
                check()
                shared[group_key] = shared.get(group_key, 0) + 1
                pending.update((other, fid))
                pairs += 1
                if sampled_ids is not None:
                    sampled_ids.add(other)
                if len(sample) < slots:
                    prior, q, _, _ = groups[group_key]
                    metres = measure.measureLine(p, q)
                    result = score(dict(row, id=key), dict(prior, id=key), metres,
                                   xy == group_key[0], {"radius_m": radius})
                    sample.append((other, metres, result["reasons"]))

        for delta in product((-1, 0, 1), repeat=3):
            for group_key in cells.get(tuple(a+b for a, b in zip(cell, delta)), ()):
                check()
                prior, q, members, marked = groups[group_key]
                amount = len(members) - shared.get(group_key, 0)
                if not amount:
                    continue
                metres = measure.measureLine(p, q)
                if metres > radius:
                    continue
                result = score(row, prior, metres, xy == group_key[0], {"radius_m": radius})
                if (result["status"] == "distinct feature" or
                        (result["status"] == "insufficient information" and xy != group_key[0])):
                    continue
                # Shared IDs were already marked. Visit each older FID once.
                pending.update(members[marked:])
                groups[group_key][3] = len(members)
                pending.add(fid)
                pairs += amount
                if slots:
                    added = 0
                    for other in members:
                        if sampled_ids and other in sampled_ids:
                            continue
                        sample.append((other, metres, result["reasons"]))
                        added += 1
                        if added == slots:
                            break
                    if len(sample) > 2 * slots:
                        sample = sorted(sample)[:slots]
        for other, metres, reasons in sorted(sample)[:slots]:
            examples.append(dict(action="review", first=other, second=fid,
                                 metres=round(metres, 3), reasons=reasons))
        if key:
            same[signature] = (fid, identity)
        if identity not in groups:
            cells.setdefault(cell, []).append(identity)
            groups[identity] = [row, p, [], 0]
        groups[identity][2].append(fid)
        retained += 1
    audit = dict(input_rows=retained+len(omitted), retained=retained, counted_once=len(omitted),
                 review_pairs=pairs, review_fids=sorted(pending), excluded_fids=sorted(omitted),
                 radius_m=radius, fields=mapping, examples=examples,
                 examples_truncated=pairs+len(omitted) > len(examples))
    return omitted, pending, audit
