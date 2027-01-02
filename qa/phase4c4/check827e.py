"""Packaged QGIS optical path with two synthetic, sparse UTM scenes."""

import json
from contextlib import contextmanager
from unittest.mock import patch

import processing
from osgeo import gdal, osr

from survey_tools.facility_ai import Centroids


def exercise(root):
    rows = [
        {"category": k, "name": n + " " + k}
        for k in ("hospital", "school")
        for n in ("Red", "Blue", "Gold")
    ]
    model = Centroids(rows, lambda: None)
    for word in ("مدرسة", "école", "escuela", "පාසල", "பள்ளி"):
        assert model.predict(word)["suggestion"] == "school"
    assert not model.predict("School Hospital")
    path = root / "optical-point.geojson"
    path.write_text(
        json.dumps(
            {
                "type": "FeatureCollection",
                "features": [
                    {
                        "type": "Feature",
                        "geometry": {"type": "Point", "coordinates": [33, 1]},
                        "properties": {},
                    }
                ],
            }
        )
    )
    crs = osr.SpatialReference()
    crs.ImportFromEPSG(32636)
    for key, val, res in [("cloud", 9, 20), ("clear", 4, 20), ("rgb", 120, 10)]:
        n = 109800 // res
        ds = gdal.GetDriverByName("GTiff").Create(
            str(root / (key + ".tif")),
            n,
            n,
            1 if res == 20 else 3,
            gdal.GDT_Byte,
            options=["TILED=YES", "SPARSE_OK=YES"],
        )
        ds.SetProjection(crs.ExportToWkt())
        ds.SetGeoTransform((450000, res, 0, 160000, 0, -res))
        for i in range(ds.RasterCount):
            ds.GetRasterBand(i + 1).WriteRaster(
                49000 // res,
                48500 // res,
                2000 // res,
                2000 // res,
                bytes([val]) * (2000 // res) ** 2,
            )
        ds = None

    @contextmanager
    def fetch(self, url, kind, check, *, validate):
        tile = root / (url + ".tif")
        validate(tile)
        yield tile, {"sha256": "synthetic"}

    scenes = [
        {"epsg": 32636, "scl": v, "visual": "rgb", "scene": v}
        for v in ("cloud", "clear")
    ]
    with (
        patch("survey_tools.health_data.retrieve", return_value=(scenes, {})),
        patch("survey_tools.geo_store.Cache.fetch", fetch),
        patch("survey_tools.facility_satellite.satellite", return_value={}),
    ):
        result = processing.run(
            "surveytools:facility_satellite",
            {
                "POINTS": str(path),
                "OPTICAL": True,
                "OFFLINE": True,
                "OUTPUT": str(root / "optical-e"),
            },
        )
    props = json.loads((root / "optical-e" / "screened.geojson").read_bytes())[
        "features"
    ][0]["properties"]
    assert props["scene"] == "clear" and props["clear_fraction"] == 1
    ds = gdal.Open(str(root / "optical-e" / props["rgb_file"]))
    assert ds.RasterCount == 3 and ds.RasterXSize == ds.RasterYSize == 101
    assert ds.ReadRaster(50, 50, 1, 1) == bytes([120]) * 3
    ds = None
    assert (
        json.loads((root / "optical-e" / "evidence.json").read_bytes())["sentinel"][
            "usable"
        ]
        == 1
    )
    print(
        "F8.2.7-E multilingual and synthetic cloudy scene recovery passed",
        result["SITES"],
        flush=True,
    )
