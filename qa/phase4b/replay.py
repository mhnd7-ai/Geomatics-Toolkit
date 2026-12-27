"""Exercise restart, unavailable provider, map tool and project selection."""

from world import sys, QgsApplication, QgsGeometry, json, Path
from qgis.PyQt.QtCore import QEventLoop, QTimer, Qt, QPoint
from qgis.PyQt.QtTest import QTest
from qgis.core import QgsProject, QgsFeature, QgsVectorLayer
from survey_tools.globe_window import Dialog
from survey_tools.geo_store import GeoError
from unittest.mock import patch


def main(cache, out):
    def wait(fn, ok=True):
        loop = QEventLoop()
        timer = QTimer()
        timer.setSingleShot(True)
        timer.timeout.connect(loop.quit)
        timer.start(100000)
        result = []

        def done(success):
            result.append(success)
            loop.quit()

        d.settled.connect(done)
        fn()
        if d.job:
            loop.exec_()
        d.settled.disconnect(done)
        assert result == [ok], d.info.text()

    out.mkdir()
    d = Dialog(None, False, cache)
    d.show()
    app.processEvents()
    with patch(
        "survey_tools.globe_window.contacts", side_effect=GeoError("Provider HTTP 502")
    ):
        wait(d.world.click, False)
        assert "502" in d.info.text()
        d.grab().save(str(out / "failed.png"))
    wait(d.retry)
    d.country.setCurrentIndex(d.country.findData("BRA"))
    d.provider.setCurrentIndex(1)
    d.level.setCurrentIndex(d.level.findData(1))
    wait(d.fetch.click)
    d.filter.setText("Sao Paulo")
    d.search_all()
    d.regions.setCurrentIndex(d.model.index(0))
    d.add.click()
    assert len(d.rows) == 1
    doc = d.snapshot()
    d.close()
    d.deleteLater()
    d = Dialog(None, False, cache)
    d.show()
    wait(lambda: d.reopen(d.settings("session", {})))
    assert doc == d.snapshot()
    d.nav.setCurrentIndex(6)
    d.output.setText(str(out / "restored"))
    wait(d.start.click)
    print(
        "Q injected 502 + cache retry and S new widget restore",
        json.dumps(doc["regions"]),
        flush=True,
    )
    d.set_rows([])
    d.custom.setChecked(True)
    d.map.reset()
    d.map.mode.setCurrentIndex(3)
    app.processEvents()
    widget = d.map.canvas.viewport()
    for dx, dy in ((0, 0), (10, 0), (10, 10), (0, 10)):
        QTest.mouseClick(
            widget,
            Qt.LeftButton,
            Qt.NoModifier,
            widget.rect().center() + QPoint(dx, dy),
        )
    QTest.mouseClick(widget, Qt.RightButton, Qt.NoModifier, widget.rect().center())
    assert len(d.rows) == 1, d.info.text()
    d.map.fit()
    d.nav.setCurrentIndex(0)
    app.processEvents()
    d.map.canvas.waitWhileRendering()
    d.grab().save(str(out / "custom.png"))
    d.set_rows([])
    layer = QgsVectorLayer("Polygon?crs=EPSG:4326", "Fixture", "memory")
    for x in (1, 4):
        f = QgsFeature()
        f.setGeometry(
            QgsGeometry.fromWkt(f"Polygon(({x} 0,{x} 1,{x + 1} 1,{x + 1} 0,{x} 0))")
        )
        assert layer.dataProvider().addFeature(f)
    layer.selectByIds([next(layer.getFeatures()).id()])
    QgsProject.instance().addMapLayer(layer)
    with patch(
        "survey_tools.globe_window.QInputDialog.getItem",
        side_effect=lambda *a: (a[3][0], True),
    ):
        d.project()
    assert len(d.rows) == 1, d.info.text()
    d.output.setText(str(out / "selected"))
    wait(d.start.click)
    print(
        "T selected extent",
        json.loads((out / "selected/selection.json").read_bytes())["extent"],
    )
    d.close()
    d.deleteLater()
    QgsProject.instance().removeMapLayer(layer.id())


if __name__ == "__main__":
    app = QgsApplication([], True)
    app.initQgis()
    with patch(
        "survey_tools.geo_store.transfer",
        side_effect=AssertionError("Unexpected network"),
    ) as guard:
        main(*map(Path, sys.argv[1:]))
        guard.assert_not_called()
    app.exitQgis()
