"""Reusable synthetic test datasets with independently derived expected results.

Usage
    python scripts/make_test_data.py write tests/data      # (re)generate the committed text datasets
    python scripts/make_test_data.py check tests/data      # fail if the committed files drifted
    python scripts/make_test_data.py dems build/dems       # write the GeoTIFF DEMs (binary, not committed)

Text datasets (CSV and JSON) are committed. GeoTIFFs are written by a small dependency-free
writer so they can be rebuilt anywhere and validated with GDAL/rasterio.

Provenance of expected values: geodesic lengths and areas come from ``pyproj.Geod`` (WGS84,
GeographicLib), a code path that is independent of QGIS. DEM expectations are exact arithmetic
on the cell formulas below. Sampling convention: nearest cell, cell centres at +0.5 pixel.
"""
import csv
import io
import json
import struct
import sys
from pathlib import Path

# --------------------------------------------------------------------------- vector datasets
POINTS_WGS84 = [  # id, longitude, latitude  (EPSG:4326, x = longitude)
    ("BM-01", 31.2357, 30.0444),      # Cairo
    ("BM-02", 31.2400, 30.0500),
    ("BM-03", 31.2300, 30.0400),
    ("نقطة-4", 32.8998, 24.0889),     # Aswan, Arabic identifier exercises UTF-8
    ("BM-05", 29.9187, 31.2001),     # Alexandria (UTM zone 35, so geographic only)
]
LINES_WGS84 = [  # id, vertices (lon, lat)
    ("equator_1deg", [(31.0, 0.0), (32.0, 0.0)]),
    ("meridian_1deg", [(31.0, 30.0), (31.0, 31.0)]),
    ("zigzag_cairo", [(31.230, 30.040), (31.232, 30.043), (31.231, 30.046), (31.236, 30.047)]),
]
POLYGONS_WGS84 = [  # id, outer ring, holes
    ("square_1deg_equator", [(0, 0), (1, 0), (1, 1), (0, 1), (0, 0)], []),
    ("block_cairo", [(31.230, 30.040), (31.231, 30.040), (31.231, 30.041), (31.230, 30.041), (31.230, 30.040)], []),
    ("block_with_hole", [(31.230, 30.040), (31.240, 30.040), (31.240, 30.050), (31.230, 30.050), (31.230, 30.040)],
     [[(31.234, 30.044), (31.236, 30.044), (31.236, 30.046), (31.234, 30.046), (31.234, 30.044)]]),
]
UTM_IDS = {"zigzag_cairo", "block_cairo", "block_with_hole"}   # entirely inside UTM zone 36N
UTM_POINT_IDS = {"BM-01", "BM-02", "BM-03", "نقطة-4"}
UTM_EPSG = 32636


def wkt_ring(points):
    return "(" + ",".join(f"{x:.10g} {y:.10g}" for x, y in points) + ")"


def wkt_line(points):
    return "LINESTRING" + wkt_ring(points)


def wkt_polygon(outer, holes):
    return "POLYGON(" + ",".join(wkt_ring(r) for r in [outer, *holes]) + ")"


def _csv_text(rows):
    buffer = io.StringIO(newline="")
    csv.writer(buffer, lineterminator="\n").writerows(rows)
    return buffer.getvalue()


def vector_files():
    """Return {filename: text} for the committed CSV datasets (needs pyproj for the UTM variants)."""
    from pyproj import Transformer
    to_utm = Transformer.from_crs(4326, UTM_EPSG, always_xy=True)

    def utm(points):
        return [tuple(round(v, 4) for v in to_utm.transform(x, y)) for x, y in points]

    files = {"points_wgs84.csv": _csv_text([("id", "x", "y"), *POINTS_WGS84])}
    rows = [("id", "x", "y")]
    for ident, lon, lat in POINTS_WGS84:
        if ident in UTM_POINT_IDS:
            rows.append((ident, *utm([(lon, lat)])[0]))
    files["points_utm36.csv"] = _csv_text(rows)
    files["lines_wgs84.csv"] = _csv_text([("id", "wkt"), *((i, wkt_line(v)) for i, v in LINES_WGS84)])
    files["lines_utm36.csv"] = _csv_text(
        [("id", "wkt"), *((i, wkt_line(utm(v))) for i, v in LINES_WGS84 if i in UTM_IDS)])
    files["polygons_wgs84.csv"] = _csv_text(
        [("id", "wkt"), *((i, wkt_polygon(o, h)) for i, o, h in POLYGONS_WGS84)])
    files["polygons_utm36.csv"] = _csv_text(
        [("id", "wkt"), *((i, wkt_polygon(utm(o), [utm(r) for r in h])) for i, o, h in POLYGONS_WGS84 if i in UTM_IDS)])
    return files


def read_dataset(path):
    with open(path, encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def parse_wkt_rings(wkt):
    body = wkt[wkt.index("(") + 1:wkt.rindex(")")]
    if wkt.startswith("POLYGON"):
        rings = [r.strip("() ") for r in body.split("),(") ] if "),(" in body else [body.strip("() ")]
        return [[tuple(map(float, pair.split())) for pair in ring.split(",")] for ring in rings]
    return [[tuple(map(float, pair.split())) for pair in body.strip("() ").split(",")]]


def expected_results(directory):
    """Recompute expected values from the CSV datasets with pyproj.Geod and pyproj transforms."""
    from pyproj import Geod, Transformer
    geod = Geod(ellps="WGS84")
    to_geo = Transformer.from_crs(UTM_EPSG, 4326, always_xy=True)
    to_utm = Transformer.from_crs(4326, UTM_EPSG, always_xy=True)
    directory = Path(directory)
    result = {"generator": "pyproj.Geod WGS84 (GeographicLib); see scripts/make_test_data.py",
              "utm_epsg": UTM_EPSG, "lines": {}, "polygons": {}, "points_reprojected": {}}

    def to_lonlat(points, utm_file):
        return [to_geo.transform(x, y) for x, y in points] if utm_file else points

    for name in ("lines_wgs84.csv", "lines_utm36.csv"):
        for row in read_dataset(directory / name):
            pts = to_lonlat(parse_wkt_rings(row["wkt"])[0], "utm" in name)
            lons, lats = zip(*pts)
            result["lines"][f'{name}:{row["id"]}'] = geod.line_length(lons, lats)
    for name in ("polygons_wgs84.csv", "polygons_utm36.csv"):
        for row in read_dataset(directory / name):
            rings = [to_lonlat(r, "utm" in name) for r in parse_wkt_rings(row["wkt"])]
            areas = [abs(geod.polygon_area_perimeter(*zip(*r))[0]) for r in rings]
            result["polygons"][f'{name}:{row["id"]}'] = areas[0] - sum(areas[1:])
    for row in read_dataset(directory / "points_wgs84.csv"):
        if row["id"] in UTM_POINT_IDS:
            x, y = to_utm.transform(float(row["x"]), float(row["y"]))
            result["points_reprojected"][row["id"]] = [x, y]
    return result


# --------------------------------------------------------------------------- GeoTIFF DEMs
# The UTM DEMs are 20 x 20 cells of 100 m and the geographic DEM is 10 x 10 cells of 0.001 degree,
# covering the same patch of Cairo. Values follow closed-form formulas so every expectation is exact.
UTM_SIZE = 20
GEO_SIZE = 10
NODATA = -9999


def dem_a(col, row):            # float32, UTM 36N, 100 m cells
    return 100 + 0.5 * col + 0.25 * row


def dem_b(col, row):            # int16, UTM 36N, same grid as A
    return 200 + 2 * col + row


def dem_geo(col, row):          # float32, EPSG:4326, 0.001 degree cells
    return 50 + col - 0.5 * row


UTM_ORIGIN = (329000.0, 3326000.0)           # upper-left corner, metres
UTM_PIXEL = 100.0
GEO_ORIGIN = (31.2300, 30.0500)              # upper-left corner, degrees
GEO_PIXEL = 0.001


def _array(function, size, holes=()):
    return [[NODATA if (c, r) in holes else function(c, r) for c in range(size)] for r in range(size)]


def dem_specs():
    """name -> dict(rows, origin, pixel, epsg, dtype, nodata)."""
    nan = float("nan")
    return {
        "dem_a_utm36.tif": dict(rows=_array(dem_a, UTM_SIZE, {(3, 3)}), origin=UTM_ORIGIN, pixel=UTM_PIXEL,
                                epsg=UTM_EPSG, dtype="float32", nodata=NODATA),
        "dem_b_utm36.tif": dict(rows=_array(dem_b, UTM_SIZE, {(5, 5)}), origin=UTM_ORIGIN, pixel=UTM_PIXEL,
                                epsg=UTM_EPSG, dtype="int16", nodata=NODATA),
        "dem_geo_wgs84.tif": dict(rows=_array(dem_geo, GEO_SIZE), origin=GEO_ORIGIN, pixel=GEO_PIXEL,
                                  epsg=4326, dtype="float32", nodata=NODATA),
        "dem_nan_utm36.tif": dict(rows=[[nan if (c, r) == (2, 2) else dem_a(c, r) for c in range(UTM_SIZE)]
                                        for r in range(UTM_SIZE)],
                                  origin=UTM_ORIGIN, pixel=UTM_PIXEL, epsg=UTM_EPSG, dtype="float32", nodata=None),
    }


def cell_centre(origin, pixel, col, row):
    return origin[0] + pixel * (col + 0.5), origin[1] - pixel * (row + 0.5)


_TYPES = {"float32": (3, 32, "f"), "int16": (2, 16, "h")}


def write_geotiff(path, rows, origin, pixel, epsg, dtype, nodata=None):
    """Write a single-band, uncompressed, north-up GeoTIFF with no third-party dependencies."""
    height, width = len(rows), len(rows[0])
    sample_format, bits, code = _TYPES[dtype]
    pixels = struct.pack(f"<{width * height}{code}", *(v for r in rows for v in r))
    geographic = epsg == 4326
    keys = [(1024, 2 if geographic else 1), (1025, 1)]
    keys += [(2048, epsg), (2054, 9102)] if geographic else [(3072, epsg), (3076, 9001)]
    geokeys = struct.pack(f"<{4 + 4 * len(keys)}H", 1, 1, 0, len(keys), *(v for k, val in keys for v in (k, 0, 1, val)))
    blobs = {
        33550: (12, 3, struct.pack("<3d", pixel, pixel, 0.0)),
        33922: (12, 6, struct.pack("<6d", 0, 0, 0, origin[0], origin[1], 0)),
        34735: (3, len(geokeys) // 2, geokeys),
    }
    if nodata is not None:
        text = (str(nodata) + "\0").encode("ascii")
        blobs[42113] = (2, len(text), text)
    inline = {256: (4, width), 257: (4, height), 258: (3, bits), 259: (3, 1), 262: (3, 1),
              273: (4, 8), 277: (3, 1), 278: (4, height), 279: (4, len(pixels)), 284: (3, 1),
              339: (3, sample_format)}
    body = bytearray(pixels)
    offset = 8 + len(body)
    entries = {tag: (kind, 1, value) for tag, (kind, value) in inline.items()}
    for tag, (kind, count, data) in sorted(blobs.items()):
        if len(body) % 2:
            body.append(0)
        offset = 8 + len(body)
        body += data
        entries[tag] = (kind, count, offset)
    if len(body) % 2:
        body.append(0)
    ifd_offset = 8 + len(body)
    out = bytearray(b"II" + struct.pack("<HI", 42, ifd_offset)) + body
    out += struct.pack("<H", len(entries))
    for tag in sorted(entries):
        kind, count, value = entries[tag]
        if tag in inline and kind == 3:
            out += struct.pack("<HHIH2x", tag, kind, count, value)
        else:
            out += struct.pack("<HHII", tag, kind, count, value)
    out += struct.pack("<I", 0)
    Path(path).write_bytes(bytes(out))


def write_dems(directory):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    for name, spec in dem_specs().items():
        write_geotiff(directory / name, **spec)
    return sorted(dem_specs())


def dem_expectations():
    """Exact expected samples for chosen query points (no external libraries needed)."""
    from pyproj import Transformer
    to_utm = Transformer.from_crs(4326, UTM_EPSG, always_xy=True)
    to_geo = Transformer.from_crs(UTM_EPSG, 4326, always_xy=True)
    cases = {}
    x, y = cell_centre(UTM_ORIGIN, UTM_PIXEL, 4, 6)
    cases["same_crs_cell_4_6"] = {
        "crs": f"EPSG:{UTM_EPSG}", "point": [x, y], "a": dem_a(4, 6), "b": dem_b(4, 6), "delta": dem_b(4, 6) - dem_a(4, 6)}
    # A cell of the geographic DEM; its centre falls well inside one UTM cell (checked below).
    gx, gy = cell_centre(GEO_ORIGIN, GEO_PIXEL, 5, 4)
    ux, uy = to_utm.transform(gx, gy)
    col, row = int((ux - UTM_ORIGIN[0]) // UTM_PIXEL), int((UTM_ORIGIN[1] - uy) // UTM_PIXEL)
    margin = min(ux - UTM_ORIGIN[0] - col * UTM_PIXEL, UTM_ORIGIN[0] + (col + 1) * UTM_PIXEL - ux,
                 UTM_ORIGIN[1] - row * UTM_PIXEL - uy, uy - (UTM_ORIGIN[1] - (row + 1) * UTM_PIXEL))
    assert 0 <= col < UTM_SIZE and 0 <= row < UTM_SIZE and margin > 5.0, (col, row, margin)
    cases["cross_crs_geographic_cell_5_4"] = {
        "crs": "EPSG:4326", "point": [gx, gy], "utm_point": [ux, uy], "utm_cell": [col, row], "margin_m": round(margin, 3),
        "a": dem_a(col, row), "b": dem_b(col, row), "geo": dem_geo(5, 4), "delta_b_a": dem_b(col, row) - dem_a(col, row),
        "delta_geo_a": dem_geo(5, 4) - dem_a(col, row)}
    cases["nodata_in_a"] = {"crs": f"EPSG:{UTM_EPSG}", "point": list(cell_centre(UTM_ORIGIN, UTM_PIXEL, 3, 3))}
    cases["nodata_in_b"] = {"crs": f"EPSG:{UTM_EPSG}", "point": list(cell_centre(UTM_ORIGIN, UTM_PIXEL, 5, 5))}
    cases["nan_cell"] = {"crs": f"EPSG:{UTM_EPSG}", "point": list(cell_centre(UTM_ORIGIN, UTM_PIXEL, 2, 2))}
    cases["outside_extent"] = {"crs": f"EPSG:{UTM_EPSG}", "point": [UTM_ORIGIN[0] - 50.0, UTM_ORIGIN[1] - 50.0]}
    assert to_geo.transform(*cases["outside_extent"]["point"])  # sanity: transformable
    return cases


# --------------------------------------------------------------------------- command line
def build_all(directory):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    for name, text in vector_files().items():
        (directory / name).write_text(text, encoding="utf-8", newline="\n")
    expected = expected_results(directory)
    expected["dems"] = dem_expectations()
    (directory / "expected.json").write_text(
        json.dumps(expected, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8", newline="\n")


def _close(a, b, tolerance=1e-6):
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_close(a[k], b[k], tolerance) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_close(x, y, tolerance) for x, y in zip(a, b))
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        return abs(a - b) <= tolerance * max(1.0, abs(a))
    return a == b


def check(directory):
    directory = Path(directory)
    problems = []
    for name, text in vector_files().items():
        if (directory / name).read_text(encoding="utf-8") != text:
            problems.append(f"{name} differs from the generator output")
    committed = json.loads((directory / "expected.json").read_text(encoding="utf-8"))
    fresh = expected_results(directory)
    fresh["dems"] = dem_expectations()
    if not _close(json.loads(json.dumps(fresh)), committed):
        problems.append("expected.json differs from recomputed expectations")
    return problems


def main(argv):
    if len(argv) != 3 or argv[1] not in ("write", "check", "dems"):
        print(__doc__)
        return 2
    action, directory = argv[1], argv[2]
    if action == "write":
        build_all(directory)
        print("Wrote datasets to", directory)
    elif action == "dems":
        print("Wrote", ", ".join(write_dems(directory)))
    else:
        problems = check(directory)
        print("\n".join(problems) or "Datasets match the generator")
        return 1 if problems else 0
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
