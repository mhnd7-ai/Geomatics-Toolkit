"""Deterministic E4 checks. No public service requests."""
from types import SimpleNamespace
from unittest.mock import Mock, patch
from survey_tools import geo_engine as engine
from survey_tools.geo_store import NetworkError, CacheMiss, GeoError
from survey_tools.globe_prepare import discover_fields
from survey_tools.globe_rules import remote_categories
from survey_tools.globe_window import Dialog
from qgis.PyQt.QtWidgets import QComboBox, QDialog
from survey_tools.globe_panels import designer


def verify(tmp):
    opts = dict(provider="overpass", fallback="cache_osm", region="region-id")
    cache = SimpleNamespace(offline=False, refresh=True)
    meta = dict(settings=opts, processed="test")
    folder = tmp / "empty-e4"
    folder.mkdir()
    def attempt(*effects):
        with patch.object(engine, "osm", side_effect=effects) as call:
            result = engine.fetch_osm(cache, folder, opts, meta, None, lambda: None, None, Mock())
            return result["fallback"], call.call_args_list

    error = NetworkError("Provider HTTP 502")
    result, calls = attempt(error, CacheMiss("missing"), None)
    assert [x.args[2]["provider"] for x in calls] == ["overpass", "overpass", "osm"]
    assert [x.args[0].offline for x in calls] == [False, True, False]
    assert result["selected"] == "osm" and result["error"]["http"] == 502
    assert not calls[1].args[0].refresh and cache.refresh
    result, calls = attempt(error, None)
    assert result["selected"] == "cache" and len(calls) == 2
    for exc in [GeoError("bad input"), InterruptedError(), CacheMiss("offline")]:
        try:
            attempt(exc)
        except type(exc) as caught:
            assert caught is exc
        else:
            raise AssertionError("Unexpected retry")
    cats = ["schools", "hospitals", "clinics"]
    exact = ["category", "=", "school"]
    other = ["name", "contains", "test"]
    assert remote_categories(cats, ["AND", exact, other]) == ["schools"]
    assert remote_categories(cats, ["OR", exact, other]) == cats
    assert remote_categories(cats, ["OR", exact, ["category", "one of", "clinic|other"]]) == ["schools", "clinics"]
    from urllib.parse import unquote_plus
    cache.fetch = Mock(side_effect=error)
    query = dict(opts, categories=cats, bbox=[1, 1, 1.01, 1.01],
                 _query_categories=remote_categories(cats, ["AND", exact, other]))
    try:
        engine.osm(cache, folder, query, {}, None, lambda: None, None)
    except NetworkError:
        url = unquote_plus(cache.fetch.call_args.args[0])
        assert "school" in url and "hospital" not in url and "clinic" not in url
        assert "test" not in url
    else:
        raise AssertionError("Expected mock outage")
    file = tmp / "fields.geojson"
    file.write_text('{"type":"FeatureCollection","features":[{"type":"Feature","properties":{"title":"ABC","count":5},"geometry":{"type":"Point","coordinates":[1,1]}}]}')
    schema = discover_fields(cache, dict(source="local", input=file), lambda: None, None)
    assert schema["title"] != schema["count"]
    d = Dialog(None, False, tmp)
    try:
        d.fallback.setCurrentIndex(3)
        assert d.options()["fallback"] == "cache_osm"
        def inspect(w):
            combo = next(c for c in w.findChildren(QComboBox) if c.isEditable())
            assert combo.itemData(combo.findText("count")) == schema["count"]
            combo.setEditText("custom")
            assert combo.currentText() == "custom"
        with patch.object(QDialog, "exec_", inspect):
            designer(d, schema)
        from qgis.PyQt.QtCore import QEventLoop, QTimer
        from qgis.core import QgsGeometry
        d.show()
        before = d.selection_digest()
        d.custom.setChecked(True)
        d.pick(QgsGeometry.fromWkt("POLYGON((2 2,2 3,3 3,3 2,2 2))"))
        assert before != d.selection_digest()
        root = tmp / "e4-coverage"
        d.output.setText(str(root))
        loop = QEventLoop()
        timer = QTimer()
        timer.setSingleShot(True)
        timer.timeout.connect(loop.quit)
        d.settled.connect(lambda ok: loop.quit())
        d.start.click()
        assert d.job is not None, d.info.text()
        timer.start(15000)
        loop.exec_()
        timer.stop()
        assert (root / "complete/summary.json").is_file(), d.info.text()
        assert "prepared" in d.settings("states", {})["coverage"][d.selection_digest()]
    finally:
        d.close()
        d.dispose()
        d.deleteLater()
