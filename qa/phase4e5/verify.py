"""Exercise offline portability, vertical operations and batched coverage."""
import hashlib
import json
import time
from unittest.mock import patch
from qgis.core import QgsGeometry, QgsRectangle, QgsDatumTransform
from survey_tools.geo_reference import egm96_height
from survey_tools.geo_store import Cache, GeoError
from survey_tools.geo_catalog import GB
from survey_tools.globe_data import record
from survey_tools.globe_prepare import coverage


def verify(tmp):
    def check():
        pass

    with patch.object(QgsDatumTransform, "operations", return_value=[]):
        try:
            egm96_height(0, 0, 100)
        except GeoError:
            pass
        else:
            raise AssertionError("Missing grid silently accepted")
    try:
        z, grids = egm96_height(0, 0, 100)
    except GeoError as exc:
        if not str(exc).startswith("EGM96 grid unavailable"):
            raise
        print("E5 grid unavailable, refusal verified")
    else:
        assert abs(z - 82.83842) < .01 and grids
        assert abs(egm96_height(0, 0, z, True)[0] - 100) < .001
        print("E5 EGM96 roundtrip", z, grids)

    c = Cache(tmp / "source", offline=True)
    k = hashlib.sha256(("json " + GB).encode()).hexdigest()
    data = b'{"fixture":true}'
    blob = c.root / (k + ".blob")
    blob.write_bytes(data)
    meta = dict(key=k, bytes=len(data), sha256=hashlib.sha256(data).hexdigest(), created=time.time())
    blob.with_suffix(".json").write_text(json.dumps(meta))
    c.pin(k, "A", check)
    assert c.inspect(k, check)["collections"] == ["A"]
    c.pin_many(k, ["A", "مجموعة", "A"], check)
    assert c.inspect(k, check)["collections"] == ["A", "مجموعة"]
    dest = tmp / "exported"
    assert c.export_group("مجموعة", dest, check) == 1
    other = Cache(dest, offline=True)
    with other.fetch(GB, "json", check) as (path, info):
        assert path.read_bytes() == data and info["collections"] == ["مجموعة"]
    blob.write_bytes(b"bad")
    try:
        c.export_group("A", tmp / "broken", check)
    except GeoError:
        assert not (tmp / "broken").exists()
    else:
        raise AssertionError("Corrupt export")
    rows = [record(QgsGeometry.fromRect(QgsRectangle(i, 0, i+1, 1)),
                   "local", "custom", 1, "v", str(i), "box") for i in range(130)]
    layer, zone = coverage(rows, True, check)
    assert zone.isGeosValid() and abs(zone.area()-130) < 1e-8 and layer.featureCount() == 1
    print("E5 portable cache and 130 polygons passed")

    from survey_tools.globe_window import Dialog
    from survey_tools import globe_panels
    from qgis.PyQt.QtWidgets import QInputDialog
    d = Dialog(None, False, tmp)
    try:
        with patch.object(QInputDialog, "getItem", return_value=("WGS 84 → EGM96", True)), \
             patch.object(QInputDialog, "getDouble", side_effect=[(0, True), (0, True), (100, True)]), \
             patch.object(globe_panels, "report") as report:
            globe_panels.height_tool(d)
            message = report.call_args.args[-1]
            assert "82.8384" in message or "grid unavailable" in message
    finally:
        d.close()
        d.dispose()
        d.deleteLater()
