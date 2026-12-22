"""Explainable entity review. Only a trusted shared ID namespace establishes identity."""

import json
import re
import unicodedata
from difflib import SequenceMatcher
from .geo_store import GeoError

TERMS = {
    "EGY": ("Governorate", "Markaz / Qism (section)"),
    "SAU": ("Region", "Governorate"),
    "ARE": ("Emirate",),
    "ITA": ("Region", "Province / metropolitan city"),
    "DEU": ("State",),
    "USA": ("State", "County or equivalent"),
    "BRA": ("State", "Municipality"),
    "JPN": ("Prefecture", "Municipality"),
    "AUS": ("State / territory", "Local authority"),
    "ZAF": ("Province", "District / metropolitan municipality"),
    "IDN": ("Province", "Regency / city"),
    "FJI": ("Division", "Province"),
    "FRA": ("Region", "Department"),
}


def normalize(v):
    s = (
        unicodedata.normalize("NFKD", str(v or "").casefold())
        .replace("ـ", "")
        .replace("ى", "ي")
    )
    return " ".join(
        re.sub(r"[^\w]+", "", word)
        for word in "".join(c for c in s if not unicodedata.combining(c)).split()
    ).strip()


def choose(sources, level, priority, year=None, parent=False):
    """Never assume that levels of different releases are legally equivalent."""
    for provider in priority:
        eligible = [
            s
            for s in sources
            if s["provider"] == provider
            and s["level"] == level
            and (year is None or str(s.get("year")) == str(year))
            and (not parent or s.get("parent_field"))
        ]
        if len(eligible) > 1:
            raise GeoError("Ambiguous release. Specify year or provider")
        if eligible:
            return eligible[0]
    raise GeoError("No matching boundary release")


def score(a, b, metres, overlap, options):
    radius = options.get("radius_m", 50)
    high = options.get("high", 0.8)
    fuzzy = options.get("fuzzy", 0.82)
    if not 0 < radius <= 50000 or not 0.6 <= high <= 1 or not 0 <= fuzzy <= 1:
        raise GeoError("Invalid matching thresholds")
    reasons = []
    name, other = normalize(a.get("name")), normalize(b.get("name"))
    same = bool(
        a.get("id")
        and a["id"] == b.get("id")
        and a.get("namespace")
        and a["namespace"] == b.get("namespace")
    )
    close = metres is not None and metres <= radius
    conflict = False
    points = 0
    if same:
        reasons.append("same scoped ID")
    if name and other:
        ratio = SequenceMatcher(None, name[:512], other[:512], autojunk=False).ratio()
        if name == other:
            reasons.append(
                "exact name" if a["name"] == b["name"] else "normalized name"
            )
            points += 0.50
        elif ratio >= fuzzy:
            reasons.append("similar name")
            points += 0.38
        else:
            conflict = True
    for key, w in [("category", 0.12), ("address", 0.12), ("phone", 0.25)]:

        def value(record):
            v = normalize(record.get(key))
            return re.sub(r"\D", "", v) if key == "phone" else v

        x, y = value(a), value(b)
        if x and y:
            if x == y:
                reasons.append(key)
                points += w
            elif key in ("category", "phone"):
                conflict = True
    if close or overlap:
        reasons.append("proximity" if close else "intersection")
        points += 0.2
    if conflict:
        reasons.append("conflicting attributes")
    if same and not conflict and (close or overlap):
        status = "confirmed exact duplicate"
    elif conflict and not same:
        status = "distinct feature"
    elif same:
        status = "potential duplicate"
    elif not (name and other or "phone" in reasons):
        status = "insufficient information"
    elif points >= high and (close or overlap) and not conflict:
        status = "high-confidence candidate"
    elif points >= 0.45 and (close or overlap or "phone" in reasons):
        status = "potential duplicate"
    else:
        status = "distinct feature"
    return dict(
        status=status,
        score=round(min(1, points), 4),
        reasons=reasons,
        distance_m=metres,
        intersection=overlap,
    )


def values(f, mapping, namespace):
    from qgis.core import QgsVariantUtils

    row = {}
    for key, field in mapping.items():
        if field not in f.fields().names():
            raise GeoError("Unknown mapped field")
        v = f[field]
        if not QgsVariantUtils.isNull(v):
            row[key] = str(v)
    row["namespace"] = namespace
    return row


def compare(left, right, o, folder, context, check, *, hierarchy=False):
    from qgis.core import (
        QgsSpatialIndex,
        QgsCoordinateTransform,
        QgsFeatureRequest,
        QgsRectangle,
    )
    from .geo_import import crs, distance
    from .geo_spatial import usable
    from collections import Counter
    import math

    index = QgsSpatialIndex()
    ref = crs(4326)
    measure = distance(ref, context)
    if not left.crs().isValid() or not right.crs().isValid():
        raise GeoError("Missing CRS")

    def transform(layer):
        t = QgsCoordinateTransform(layer.crs(), ref, context)
        t.setAllowFallbackTransforms(False)
        if not t.isValid():
            raise GeoError("Unavailable transformation")
        return t

    ta, tb = transform(left), transform(right)

    def geo(f, t):
        g = usable(f.geometry())
        if int(g.transform(t)) != 0:
            raise GeoError("Coordinate transformation failed")
        return usable(g)

    mappings = o.get("mapping", [{"name": "name"}, {"name": "name"}])
    spaces = o.get("namespaces", ["left", "right"])
    ids = {}
    for f in right.getFeatures():
        check()
        row = values(f, mappings[1], spaces[1])
        f.setGeometry(geo(f, tb))
        if not index.addFeature(f):
            raise GeoError("Cannot index entities")
        if row.get("id"):
            ids.setdefault(row["id"], []).append(f.id())
    radius = o.get("radius_m", 50)
    if not 0 < radius <= 50000:
        raise GeoError("Invalid matching radius")
    totals = Counter()
    with (folder / "review.jsonl").open("x", encoding="utf8") as out:
        for f in left.getFeatures():
            check()
            a = values(f, mappings[0], spaces[0])
            g = geo(f, ta)
            box = g.boundingBox()
            lat = max(abs(box.yMinimum()), abs(box.yMaximum()))
            dx = min(
                360,
                radius
                / 110000
                / max(1e-8, math.cos(math.radians(min(90, lat + radius / 110000)))),
            )
            box.grow(dx)
            hits = set(ids.get(a.get("parent" if hierarchy else "id"), []))
            for delta in (-360, 0, 360):
                hits.update(
                    index.intersects(
                        QgsRectangle(
                            box.xMinimum() + delta,
                            box.yMinimum(),
                            box.xMaximum() + delta,
                            box.yMaximum(),
                        )
                    )
                )
            candidates = []
            for other in (
                right.getFeatures(QgsFeatureRequest().setFilterFids(list(hits)))
                if hits
                else ()
            ):
                check()
                if left is right and other.id() <= f.id():
                    continue
                b = values(other, mappings[1], spaces[1])
                h = geo(other, tb)
                intersects = g.intersects(h)
                same = a.get("parent" if hierarchy else "id") and a.get(
                    "parent" if hierarchy else "id"
                ) == b.get("id")
                if hierarchy:
                    if not same and not intersects:
                        continue
                    contains = h.contains(g)
                    entry = dict(
                        status="validated"
                        if same and contains
                        else "code conflict"
                        if same
                        else "candidate"
                        if contains
                        else "border",
                        contained=contains,
                        code_match=bool(same),
                    )
                else:
                    metres = (
                        measure.measureLine(g.asPoint(), h.asPoint())
                        if g.type() == h.type() == 0
                        and not (g.isMultipart() or h.isMultipart())
                        else None
                    )
                    if (
                        not same
                        and not intersects
                        and (metres is None or metres > radius)
                    ):
                        continue
                    entry = score(a, b, metres, intersects, o)
                if g.type() == h.type() == 2 and intersects:
                    intersection = g.intersection(h)
                    if intersection.lastError():
                        raise GeoError("Invalid overlap")
                    entry["intersection_m2"] = measure.measureArea(intersection)
                candidates.append(
                    dict(
                        entry,
                        left=f.id(),
                        right=other.id(),
                        source_ids=[a.get("id"), b.get("id")],
                    )
                )
            if hierarchy and sum(r["contained"] for r in candidates) > 1:
                totals["ambiguous"] += 1
            if not candidates:
                totals["no_candidate"] += 1
            for row in candidates:
                totals[row["status"]] += 1
                out.write(json.dumps(row, allow_nan=False, ensure_ascii=False) + "\n")
    return dict(totals)


def integrate(left, right, o, folder, context, check):
    """Non-destructive union. Preserve every row and record source field decisions."""
    from qgis.core import (
        QgsCoordinateTransform,
        QgsFeature,
        QgsField,
        QgsFields,
        QgsMemoryProviderUtils,
        QgsWkbTypes,
    )
    from qgis.PyQt.QtCore import QMetaType
    from .geo_import import crs
    from .geo_spatial import usable
    import sqlite3
    from contextlib import closing

    maps = o["mapping"]
    names = list(dict.fromkeys(k for m in maps for k in m))
    spaces = o.get("namespaces", ["left", "right"])
    policy = o.get("policy", "retain")
    if policy not in ("retain", "prefer_left", "prefer_right") or not all(
        "id" in m for m in maps
    ):
        raise GeoError("Select ID fields and a merge policy")
    target = crs(o["target_epsg"]) if "target_epsg" in o else left.crs()
    wkb = QgsWkbTypes.multiType(left.wkbType())
    if QgsWkbTypes.multiType(right.wkbType()) != wkb or not target.isValid():
        raise GeoError("Incompatible inputs")
    fields = QgsFields()
    kinds = {
        "number": QMetaType.Type.Double,
        "text": QMetaType.Type.QString,
        "integer": QMetaType.Type.LongLong,
    }
    for name in names + [
        "source_key",
        "source_version",
        "source_fid",
        "field_origins",
        "conflict_fields",
    ]:
        t = (
            o.get("types", {}).get(name, "text")
            if name in names and name != "id"
            else "text"
        )
        if (
            t not in kinds
            or fields.lookupField(name) >= 0
            or not fields.append(QgsField(name, kinds[t]))
        ):
            raise GeoError("Invalid canonical field")
    result = QgsMemoryProviderUtils.createMemoryLayer("Combined", fields, wkb, target)
    with (
        closing(sqlite3.connect("")) as db,
        (folder / "conflicts.jsonl").open("x", encoding="utf8") as log,
    ):
        db.execute(
            "create table records(k text, s integer, fid text, attributes text, geom blob)"
        )
        db.execute("create index lookup on records(k)")
        conflicts = 0
        for i, layer in enumerate((left, right)):
            t = QgsCoordinateTransform(layer.crs(), target, context)
            t.setAllowFallbackTransforms(False)
            if not t.isValid():
                raise GeoError("Missing transformation")
            for f in layer.getFeatures():
                check()
                row = values(f, maps[i], spaces[i])
                if not row.get("id", "").strip():
                    raise GeoError("Missing identifier")
                g = usable(f.geometry())
                if int(g.transform(t)) != 0 or not g.convertToMultiType():
                    raise GeoError("Cannot align geometry")
                db.execute(
                    "insert into records values(?,?,?,?,?)",
                    (row["id"], i, str(f.id()), json.dumps(row), bytes(g.asWkb())),
                )
        from qgis.core import QgsGeometry
        import math

        for key, i, fid, raw, wkbdata in db.execute("select * from records"):
            check()
            origin = json.loads(raw)
            row = origin.copy()
            origins = {k: [i, maps[i][k]] for k in names if k in row}
            differences = set()
            if spaces[0] == spaces[1]:
                for j, fid2, other, other_geo in db.execute(
                    "select s,fid,attributes,geom from records where k=? and s!=?",
                    (key, i),
                ):
                    data = json.loads(other)
                    diff = [
                        k for k in names if k in row and k in data and row[k] != data[k]
                    ]
                    if other_geo != wkbdata:
                        diff.append("geometry")
                    if diff and i == 0:
                        conflicts += 1
                        log.write(
                            json.dumps(
                                dict(
                                    id=key, fids=[fid, fid2], fields=diff, policy=policy
                                )
                            )
                            + "\n"
                        )
                    differences.update(diff)
                    if policy == ("prefer_right" if j else "prefer_left"):
                        if (
                            db.execute(
                                "select count(*) from records where k=? and s=?",
                                (key, j),
                            ).fetchone()[0]
                            != 1
                        ):
                            raise GeoError("Ambiguous priority record")
                        for k in names:
                            if k in data:
                                row[k] = data[k]
                                origins[k] = [j, maps[j][k]]
            attrs = []
            for name in names:
                v = row.get(name)
                if v is not None and name != "id":
                    typ = o.get("types", {}).get(name)
                    if typ == "number":
                        v = float(v)
                        if not math.isfinite(v):
                            raise GeoError("Non-finite attribute")
                    if typ == "integer":
                        v = int(v)
                    if name in o.get("normalize_fields", []):
                        v = normalize(v)
                attrs.append(v)
            g = QgsGeometry()
            g.fromWkb(wkbdata)
            f = QgsFeature(fields)
            f.setGeometry(g)
            f.setAttributes(
                attrs
                + [
                    spaces[i],
                    o.get("versions", ["", ""])[i],
                    fid,
                    json.dumps(origins),
                    json.dumps(sorted(differences)),
                ]
            )
            if not result.dataProvider().addFeature(f):
                raise GeoError("Integration write failed")
    result.updateExtents()
    return result, conflicts
