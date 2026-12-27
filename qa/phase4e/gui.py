"""Opt-in Atlas GUI acceptance on an isolated QGIS profile and real providers."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from qgis.core import QgsApplication, QgsGeometry, QgsRectangle, QgsVectorLayer
from qgis.PyQt.QtCore import QEventLoop, QTimer, Qt, QEvent


def exercise(root, name, x, y, arabic, region=""):
    from survey_tools.globe import SOURCES
    from survey_tools.globe_window import Dialog

    d = Dialog(None, arabic, root / "cache")
    d.show()
    try:
        radius = .12 if region else .015
        d.custom.setChecked(True)
        d.pick(QgsGeometry.fromRect(QgsRectangle(x-radius, y-radius, x+radius, y+radius)))
        d.load.setChecked(False)
        d.source.setCurrentIndex(SOURCES.index("overpass"))
        d.region.setText(region)
        d.fallback.setCurrentIndex(2 if region else 0)
        d.geometry.setCurrentIndex(1)
        d.operation.setCurrentIndex(0)
        d.recommend()
        ids = []
        for offline in (False, True):
            d.offline.setChecked(offline)
            wanted = {"schools", "hospitals", "pharmacies"}
            for item in d.items():
                item.setCheckState(Qt.Checked if item.data(Qt.UserRole) in wanted else Qt.Unchecked)
            assert set(d.chosen()) == wanted
            dest = root / (name + str(offline))
            d.output.setText(str(dest))
            d.nav.setCurrentIndex(6)
            loop = QEventLoop()
            done = []

            def settled(ok):
                done.append(ok)
                loop.quit()

            timer = QTimer()
            timer.setSingleShot(True)
            timer.timeout.connect(loop.quit)
            d.settled.connect(settled)
            timer.start(180000)
            d.start.click()
            if d.job:
                loop.exec_()
            timer.stop()
            d.settled.disconnect(settled)
            assert done == [True], (name, d.info.text())
            info = json.loads((dest / "original/metadata.json").read_bytes())
            receipt = info["receipts"][0]
            assert receipt["cache"] == ("hit" if offline else "download")
            assert receipt["host"] == ("download.geofabrik.de" if region else "overpass-api.de")
            parts = json.loads((dest / "complete/summary.json").read_bytes())
            part = next(p for p in parts if p["name"] == "features")
            layer = QgsVectorLayer(str(dest / "features/data.gpkg"), "output", "ogr")
            assert layer.isValid() and layer.featureCount() == part["count"] > 0
            refs = sorted(f["osm_ref"] for f in layer.getFeatures())
            assert all(refs)
            ids.append(refs)
            print("GUI_RESULT", name, d.arabic, receipt["host"], receipt["cache"],
                  len(refs), receipt.get("recovery"), flush=True)
            del layer
        assert ids[0] == ids[1]
    finally:
        d.close()
        d.dispose()
        QgsApplication.sendPostedEvents(None, QEvent.DeferredDelete)


if __name__ == "__main__":
    QgsApplication.setPrefixPath("/usr", True)
    app = QgsApplication([], True)
    app.initQgis()
    try:
        with TemporaryDirectory() as tmp:
            for args in [("Cairo", 31.244, 30.048, True), ("Tokyo", 139.704, 35.691, False),
                         ("Sydney", 151.208, -33.874, False), ("Monaco", 7.42, 43.735, True, "monaco")]:
                exercise(Path(tmp), *args)
    finally:
        app.exitQgis()
