"""No network or credentials. Exercise packaged Processing with simulated Google calls."""
import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import processing
from qgis.core import QgsProcessingException
from survey_tools import earth_engine_cloud as cloud


def run(base, out, mode=2, **extras):
    args = dict(AREAS=str(base/"coverage/data.gpkg"), YEAR=4, MODE=mode,
                PROJECT="example-project", OUTPUT=str(out), WAIT=0)
    args.update(extras)
    result = processing.run("surveytools:earth_engine_cloud", args)
    return json.loads(Path(result["STATUS"]).read_text())


def client():
    ee = MagicMock()
    images = ee.ImageCollection.return_value.filterDate.return_value
    images.size.return_value.getInfo.return_value = 1
    image = images.first.return_value.select.return_value
    image.projection.return_value.getInfo.return_value = dict(
        crs="EPSG:4326", transform=[1/120, 0, -180, 0, -1/120, 90])
    ee.batch.Export.image.toDrive.return_value.id = "TEST123"
    ee.data.getTaskStatus.return_value = [dict(state="COMPLETED")]
    return ee


def international(base, out, code):
    ee = client()
    with patch.object(cloud, "sdk", return_value=ee):
        assert run(base, out)["state"] == "COMPLETED"
    spec = json.loads((out/"task.json").read_text())
    assert spec["submitted"] and spec["task_id"] == "TEST123"
    ee.Initialize.assert_called_once_with(project="example-project")
    ee.Authenticate.assert_not_called()
    ee.Geometry.Rectangle.assert_called_once_with(spec["bounds"], "EPSG:4326", False)
    ee.batch.Export.image.toDrive.return_value.start.assert_called_once_with()
    args = ee.batch.Export.image.toDrive.call_args.kwargs
    assert args["formatOptions"]["noData"] == -9999 and args["crsTransform"][0] == 1/120
    print("F4.1 simulated export passed", code, flush=True)


def verify(tmp):
    base = tmp/"egy"
    ee = client()
    start = ee.batch.Export.image.toDrive.return_value.start
    with patch.object(cloud, "sdk", return_value=ee):
        assert run(base, tmp/"login", 1)["state"] == "CONNECTED"
        ee.Authenticate.assert_called_once_with(auth_mode="localhost:0", quiet=False)
        ee.data.getTaskStatus.side_effect = [[dict(state=s)] for s in ("READY", "RUNNING", "COMPLETED")]
        assert run(base, tmp/"submit")["state"] == "READY"
        with patch.object(cloud, "monotonic", side_effect=range(0, 1000, 15)):
            assert run(base, tmp/"resume", 3, TASK_ID="TEST123", WAIT=180)["state"] == "COMPLETED"
        assert start.call_count == 1
        for state in ("FAILED", "CANCELLED", "UNKNOWN"):
            ee.data.getTaskStatus.side_effect = [[dict(state=state)]]
            try:
                run(base, tmp/state, 3, TASK_ID="TEST123")
            except QgsProcessingException:
                pass
            else:
                raise AssertionError(state)
        assert start.call_count == 1
        start.side_effect = RuntimeError("sensitive provider detail")
        try:
            run(base, tmp/"uncertain")
        except QgsProcessingException as exc:
            assert "sensitive" not in str(exc)
        else:
            raise AssertionError("unexpected success")
        assert start.call_count == 2
        assert json.loads((tmp/"uncertain/status.json").read_text())["state"] == "SUBMISSION_UNCONFIRMED"
    print("F4.1 sign-in, pause, resume, failure, cancellation and uncertain submission passed", flush=True)
