"""Guard the reusable datasets in tests/data and the dependency-free GeoTIFF writer."""
import importlib.util
import math
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "tests" / "data"
spec = importlib.util.spec_from_file_location("make_test_data", ROOT / "scripts" / "make_test_data.py")
data = importlib.util.module_from_spec(spec)
spec.loader.exec_module(data)

HAS_RASTERIO = importlib.util.find_spec("rasterio") is not None


class DatasetTests(unittest.TestCase):
    def test_committed_files_match_the_generator(self):
        self.assertEqual(data.check(DATA), [])

    def test_known_geodesic_anchors(self):
        import json
        expected = json.loads((DATA / "expected.json").read_text(encoding="utf-8"))
        # One degree of longitude on the equator is a * pi / 180 on the WGS84 ellipsoid.
        self.assertAlmostEqual(expected["lines"]["lines_wgs84.csv:equator_1deg"],
                               6378137.0 * math.pi / 180, places=6)
        # The one-degree equatorial square is a textbook value, 12,308,778,361 square metres.
        self.assertAlmostEqual(expected["polygons"]["polygons_wgs84.csv:square_1deg_equator"] / 1e6,
                               12308.778361, delta=1e-4)

    def test_polygon_with_hole_matches_local_ellipsoidal_rectangles(self):
        import json
        areas = json.loads((DATA / "expected.json").read_text(encoding="utf-8"))["polygons"]
        a, e2 = 6378137.0, 2 / 298.257223563 - (1 / 298.257223563) ** 2

        def rectangle(lon_span, lat_span, mid_lat):
            phi = math.radians(mid_lat)
            w = math.sqrt(1 - e2 * math.sin(phi) ** 2)
            north_radius, meridional = a / w, a * (1 - e2) / w**3
            return (north_radius * math.cos(phi) * math.radians(lon_span)) * (meridional * math.radians(lat_span))

        outer = rectangle(0.010, 0.010, 30.045)
        hole = rectangle(0.002, 0.002, 30.045)
        self.assertAlmostEqual(areas["polygons_wgs84.csv:block_with_hole"] / (outer - hole), 1.0, delta=1e-4)
        self.assertAlmostEqual(areas["polygons_wgs84.csv:block_cairo"] / rectangle(0.001, 0.001, 30.0405),
                               1.0, delta=1e-4)

    def test_utm_and_geographic_variants_agree(self):
        import json
        expected = json.loads((DATA / "expected.json").read_text(encoding="utf-8"))
        for kind in ("lines", "polygons"):
            for key, value in expected[kind].items():
                if "_utm36.csv" in key:
                    twin = expected[kind][key.replace("_utm36", "_wgs84")]
                    # UTM vertices are rounded to 0.1 mm, so the two files differ by about 1e-6 relative.
                    self.assertAlmostEqual(value / twin, 1.0, delta=1e-5, msg=key)

    def test_dem_expectations_are_exact_arithmetic(self):
        cases = data.dem_expectations()
        same = cases["same_crs_cell_4_6"]
        self.assertEqual((same["a"], same["b"], same["delta"]), (103.5, 214, 110.5))
        cross = cases["cross_crs_geographic_cell_5_4"]
        self.assertGreater(cross["margin_m"], 5)      # sample lies well inside one cell of every DEM
        self.assertEqual(cross["delta_b_a"], cross["b"] - cross["a"])

    @unittest.skipUnless(HAS_RASTERIO, "rasterio (GDAL) is not installed")
    def test_geotiffs_are_valid_for_gdal(self):
        import rasterio
        with tempfile.TemporaryDirectory() as tmp:
            data.write_dems(tmp)
            for name, spec_ in data.dem_specs().items():
                with self.subTest(name=name), rasterio.open(Path(tmp) / name) as dataset:
                    self.assertEqual(dataset.driver, "GTiff")
                    self.assertEqual(dataset.crs.to_epsg(), spec_["epsg"])
                    self.assertEqual(dataset.dtypes[0], spec_["dtype"])
                    self.assertEqual(dataset.nodata, spec_["nodata"])
                    self.assertEqual(tuple(dataset.transform)[:6],
                                     (spec_["pixel"], 0.0, spec_["origin"][0], 0.0, -spec_["pixel"], spec_["origin"][1]))
                    pixels = dataset.read(1)
                    for r, row in enumerate(spec_["rows"]):
                        for c, want in enumerate(row):
                            got = float(pixels[r][c])
                            self.assertTrue(got == want or (math.isnan(got) and math.isnan(want)), (c, r))

    def test_writer_output_is_deterministic_and_well_formed(self):
        import struct
        with tempfile.TemporaryDirectory() as first, tempfile.TemporaryDirectory() as second:
            data.write_dems(first)
            data.write_dems(second)
            for name in data.dem_specs():
                blob = (Path(first) / name).read_bytes()
                self.assertEqual(blob, (Path(second) / name).read_bytes())
                self.assertEqual(blob[:4], b"II*\x00")
                ifd = struct.unpack_from("<I", blob, 4)[0]
                count = struct.unpack_from("<H", blob, ifd)[0]
                tags = [struct.unpack_from("<H", blob, ifd + 2 + 12 * i)[0] for i in range(count)]
                self.assertEqual(tags, sorted(tags))           # TIFF requires ascending tag order
                for required in (256, 257, 258, 273, 279, 33550, 33922, 34735):
                    self.assertIn(required, tags)


if __name__ == "__main__":
    unittest.main()
