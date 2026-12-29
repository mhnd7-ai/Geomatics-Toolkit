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


def verify_drive(tmp, sample=None):
    import hashlib
    import shutil
    import numpy as np
    from count_grids import write
    from survey_tools import earth_drive as drive
    fixture = tmp/"drive.tif"
    if sample:
        x, y, code = sample
        write(fixture, x, y, np.full((3,3), 10.), -9999)
    else:
        write(fixture, 0, 1/120, np.full((1,4), 5.), -9999)
    ee = client()
    prefix = "ee_gpw_v4_population_count_rev11_2020_30_sec_" + "a"*24
    ee.data.getTaskStatus.return_value = [dict(state="COMPLETED", description=prefix)]
    files = MagicMock()
    item = dict(id="test", size=fixture.stat().st_size, sha256Checksum=hashlib.sha256(fixture.read_bytes()).hexdigest())
    response = files.list.return_value.execute
    response.return_value = dict(files=[item])
    with patch.object(cloud,"sdk",return_value=ee), patch.object(cloud.secrets,"token_hex",return_value="a"*24), \
            patch.object(drive,"client",return_value=files), patch.object(
                drive,"stream",side_effect=lambda api, meta, path, check: shutil.copyfile(fixture,path)):
        if sample:
            from qgis.core import QgsProcessingContext
            out = tmp/(code+"-drive")
            out.mkdir()
            spec = dict(drive_prefix=prefix, bounds=[x,y-3/120,x+3/120,y])
            result = drive.retrieve(ee, spec, prefix, out, QgsProcessingContext().transformContext(), lambda: None)
            assert result["valid_cells"] == 9
            print("F4.2 simulated Drive sample passed", code, flush=True)
            return out/result["file"]
        out = tmp/"drive-test"
        data = run(tmp/"seam",out,DOWNLOAD=True)
        assert data["download"]["valid_cells"] == 4
        assert (out/data["download"]["file"]).read_bytes() == fixture.read_bytes()
        params = dict(TASK_ID="TEST123", ORIGINAL=str(out/"task.json"), DOWNLOAD=True)
        assert run(tmp/"seam", tmp/"resumed-drive", 3, **params)["download"] == data["download"]
        for name in ("duplicates","checksum","bounds"):
            if name == "duplicates":
                response.return_value = dict(files=[item,item])
            elif name == "checksum":
                response.return_value = dict(files=[dict(item,sha256Checksum="0"*64)])
            else:
                response.return_value = dict(files=[item])
                spec = json.loads((out/"task.json").read_text())
                spec["bounds"][0] = -1
                (out/"task.json").write_text(json.dumps(spec))
            try:
                run(tmp/"seam", tmp/name, 3, **params)
            except QgsProcessingException:
                assert not list((tmp/name).glob("*.tif"))
            else:
                raise AssertionError(name)
        ee.batch.Export.image.toDrive.return_value.start.assert_called_once()
    print("F4.2 simulated Drive load, duplicates, checksum and bounds passed",flush=True)


def native54(base, tmp):
    import numpy as np
    from osgeo import gdal
    from qgis.core import QgsRasterLayer
    from survey_tools import earth_engine
    folder = Path(__file__).parent/"f54"
    from survey_tools.geo_store import filehash
    digest = filehash(base/"coverage/data.gpkg",lambda:None)
    for code,x,y in [("EG",29.9,31.18),("LU",6.12,49.6),("SG",103.83,1.3)]:
        preview_path = tmp/(code+"-preview.tif")
        preview_path.write_bytes((folder/(code+".tif")).read_bytes())
        preview = QgsRasterLayer(str(preview_path),code,"gdal")
        assert preview.isValid() and preview.crs().authid() == "EPSG:4326"
        del preview
        data = np.load(folder/(code+".npy"),allow_pickle=False)
        ee = client()
        ee.data.computePixels.return_value = data
        out = tmp/("native-"+code)
        with patch.object(cloud,"sdk",return_value=ee), patch.object(
                earth_engine,"area_bounds",return_value=((x,y,x+.015,y+.015),{"sha256":digest})):
            report = run(base,out,4)
            assert report["valid"] == data.size
            ds = gdal.Open(str(out/report["file"]))
            assert np.array_equal(ds.ReadAsArray(),data["population_count"])
            ds = None
            ee.data.computePixels.assert_called_once()
            ee.Image.assert_called_once_with("JRC/GHSL/P2023A/GHS_POP/2020")
            data["x"] += 1
            try:
                run(base,tmp/("shift-"+code),4)
            except QgsProcessingException:
                assert not (tmp/("shift-"+code)).exists()
            else:
                raise AssertionError("Shifted GHSL accepted")
        print("F5.4 real pixels and preview replay",code,flush=True)
    # Exercise tile seams, the short final row/column and a real zero.
    def pixels(request):
        grid = request["grid"]
        affine = grid["affineTransform"]
        x0 = (affine["translateX"]+18041000)/100
        y0 = (9000000-affine["translateY"])/100
        shape = grid["dimensions"]["height"],grid["dimensions"]["width"]
        m = np.empty(shape,dtype=[("x","f8"),("y","f8"),("population_count","f4")])
        m["x"] = x0+np.arange(shape[1])+.5
        m["y"] = y0+np.arange(shape[0])[:,None]+.5
        m["population_count"] = (m["x"]+m["y"]) % 71
        return m

    ee = client()
    ee.data.computePixels.side_effect = pixels
    out = tmp/"native-seams"
    with patch.object(cloud,"sdk",return_value=ee), patch.object(
            earth_engine,"area_bounds",return_value=((29,30,30,31),{"sha256":digest})):
        report = run(base,out,4)
    assert ee.data.computePixels.call_count >= 4
    ds = gdal.Open(str(out/report["file"]))
    values = ds.ReadAsArray()
    assert report["valid"] == values.size and values.min() == 0
    assert np.all(np.diff(values,axis=0)%71 == 1) and np.all(np.diff(values,axis=1)%71 == 1)
    print("F5.4 native tile seams passed",flush=True)
