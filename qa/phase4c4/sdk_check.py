"""Run separately with Earth Engine's offline algorithm catalog and QGIS Python."""
from unittest.mock import patch

import ee
from ee.apitestcase import ApiTestCase
from survey_tools.earth_engine_cloud import drive_task


def info(obj):
    if isinstance(obj, ee.Number):
        return 1
    return {"crs": "EPSG:4326", "transform": [1/120, 0, -180, 0, -1/120, 90]}


if __name__ == "__main__":
    case = ApiTestCase()
    case.setUp()
    try:
        result = {"name": "projects/example-test/operations/ABC"}
        with patch.object(ee.data, "computeValue", side_effect=info), patch.object(
                ee.data, "exportImage", return_value=result) as send:
            spec = dict(year=2020, expected_file="ee_gpw_v4_population_count_rev11_2020_30_sec.tif",
                        bounds=[29, 30, 31, 32])
            task = drive_task(ee, spec)
            task.start()
            assert task.id == "ABC" and send.call_count == 1
            opts = task.config["fileExportOptions"]
            assert opts["driveDestination"]["filenamePrefix"] + ".tif" == spec["expected_file"]
            assert opts["geoTiffOptions"]["noData"]["floatValue"] == -9999
            print("Offline SDK task passed", ee.__version__)
    finally:
        case.tearDown()
