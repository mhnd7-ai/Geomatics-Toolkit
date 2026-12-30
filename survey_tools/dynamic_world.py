"""Per-point land-cover evidence. Only explicitly enabled calls send locations."""

import hashlib
import json
import math
import time
from collections import defaultdict
from datetime import date

from .geo_resume import atomic

ASSET = "GOOGLE/DYNAMICWORLD/V1"
KEYS = ("prior", "current")
BATCH = 100


def expression(ee, points, year):
    """Two annual means on a common 10 m grid with independent valid image counts."""
    region = ee.Geometry.MultiPoint([list(p) for p in points])
    sites = ee.FeatureCollection(
        [
            ee.Feature(ee.Geometry.Point(list(p)), {"slot": i})
            for i, p in enumerate(points)
        ]
    )
    source = ee.ImageCollection(ASSET).filterBounds(region).select("built")
    empty = ee.Image.constant(0).rename("built").toFloat().selfMask()
    images = []
    for name, y in zip(KEYS, (year - 1, year)):
        series = source.filterDate(f"{y}-01-01", f"{y + 1}-01-01").merge(
            ee.ImageCollection.fromImages([empty])
        )
        images.extend([series.mean().rename(name), series.count().rename(name + "_n")])
    return (
        ee.Image.cat(*images)
        .reduceRegions(
            collection=sites,
            reducer=ee.Reducer.first(),
            scale=10,
            crs="EPSG:4326",
            tileScale=2,
        )
        .select(["slot", "prior", "prior_n", "current", "current_n"], None, False)
    )


def checked(features, size):
    result = {}
    for feature in features:
        row = feature["properties"]
        idx = row["slot"]
        if type(idx) is not int or not 0 <= idx < size or idx in result:
            raise ValueError("Mismatched Earth Engine response")
        data = {}
        for key in KEYS:
            n = row.get(key + "_n")
            v = row.get(key)
            if n is None:
                n = 0
            if type(n) is not int or n < 0 or (n == 0 and v is not None):
                raise ValueError("Invalid observation count")
            if n and (type(v) not in (int, float) or not 0 <= v <= 1):
                raise ValueError("Invalid built probability")
            data[key], data[key + "_n"] = v, n
        result[idx] = data
    if len(result) != size:
        raise ValueError("Partial batch")
    return [result[i] for i in range(size)]


def batches(points):
    groups = defaultdict(list)
    for x, y in sorted(set(points)):
        groups[math.floor(x), math.floor(y)].append((x, y))
    for group in groups.values():
        for i in range(0, len(group), BATCH):
            yield group[i : i + BATCH]


def digest(obj):
    return hashlib.sha256(
        json.dumps(obj, sort_keys=True, allow_nan=False).encode()
    ).hexdigest()


def run(points, year, root, connect, check, budget, offline=False):
    """Cache validated batches atomically. Resuming never submits a Drive task."""
    if not 2017 <= year < date.today().year or not 1 <= budget <= 500:
        raise ValueError(
            "Choose two completed years after 2015 and a valid batch budget"
        )
    root.mkdir(parents=True, exist_ok=True)
    stats = {
        "asset": ASSET,
        "years": [year - 1, year],
        "scale_m": 10,
        "fetched": 0,
        "cached": 0,
        "failed": 0,
        "skipped": 0,
        "offline": offline,
        "receipts": [],
    }
    samples = {}
    ee = None
    attempts = failures = 0
    for group in batches(points):
        check()
        key = digest([ASSET, "annual-built-v1", year, group])
        path = root / (key + ".json")
        cached = False
        try:
            if path.stat().st_size > 100000:
                raise ValueError("Invalid cache size")
            data = json.loads(path.read_bytes())
            body = data["body"]
            if (
                data["digest"] != digest(body)
                or body["key"] != key
                or not 0 <= time.time() - body["retrieved"] <= 30 * 86400
            ):
                raise ValueError("Stale or damaged cache")
            values = checked(body["features"], len(group))
            cached = True
        except (
            OSError,
            KeyError,
            TypeError,
            ValueError,
            AttributeError,
            RecursionError,
        ):
            if offline or attempts >= budget or failures >= 3:
                stats["skipped"] += 1
                continue
            attempts += 1
            try:
                if ee is None:
                    ee = connect()
                response = expression(ee, group, year).getInfo()
                values = checked(response["features"], len(group))
            except Exception:  # noqa: BLE001 - SDK and transport errors must stay private.
                # Do not serialize SDK exceptions or their credential-bearing requests.
                check()
                failures = 3 if ee is None else failures + 1
                stats["failed"] += 1
                continue
            check()
            failures = 0
            body = {
                "key": key,
                "retrieved": time.time(),
                "features": [
                    {"properties": {"slot": i, **v}} for i, v in enumerate(values)
                ],
            }
            atomic(path, {"body": body, "digest": digest(body)})
        stats["cached" if cached else "fetched"] += 1
        stats["receipts"].append(
            {"digest": digest(body), "retrieved": body["retrieved"], "cached": cached}
        )
        samples.update(zip(group, values))
    return samples, stats
