import faulthandler, os, sys, time, threading, traceback
from qgis import utils
from qgis.core import QgsApplication, QgsGeometry, QgsVectorLayer, QgsFeature
from qgis.PyQt.QtCore import QTimer, QEvent
from qgis.PyQt.QtWidgets import QApplication
from qgis.gui import QgsMapCanvas

from qgis.core import Qgis

diagnostics = open(os.environ["C_LOG"], "a", encoding="utf-8")
faulthandler.enable(diagnostics)
sys.stderr = diagnostics


def log(*args):
    print(round(time.monotonic(), 4), *args, file=diagnostics, flush=True)


def probe():
    try:
        log("version", Qgis.QGIS_VERSION)
        assert Qgis.QGIS_VERSION_INT == 34416
        app = QgsApplication.instance()
        app.messageLog().messageReceived.connect(
            lambda msg, tag, level: log(tag, level, str(msg)[:140])
        )
        utils.updateAvailablePlugins()
        v = os.environ["VERSION"]
        mode = int(os.environ["MODE"])
        if v != "none":
            assert utils.loadPlugin("survey_tools") and utils.startPlugin(
                "survey_tools"
            )
        log("opened", v, mode, threading.active_count())
        if mode:
            layer = QgsVectorLayer("Polygon?crs=EPSG:4326", "stress", "memory")
            f = QgsFeature()
            f.setGeometry(QgsGeometry.fromWkt("POLYGON((-1 0,0 0,0 1,-1 1,-1 0))"))
            assert layer.dataProvider().addFeatures([f] * 500)[0]
            c = QgsMapCanvas()
            c.setLayers([layer])
            c.setExtent(layer.extent())
            c.show()
            c.refresh()
            app.processEvents()
            if v.startswith("1.10"):
                for i in range(mode):
                    utils.plugins["survey_tools"].globe_action.trigger()
                    d = utils.plugins["survey_tools"].studio
                    d.custom.setChecked(True)
                    d.pick(f.geometry())
                    d.map.canvas.refresh()
                    app.processEvents()

                    def work(check, report):
                        for j in range(500):
                            check()
                            time.sleep(0.001)

                    d.submit("owned", work, lambda _: None)
                    log(
                        "drawing",
                        d.map.canvas.isDrawing(),
                        app.taskManager().countActiveTasks(),
                    )
                    if i + 1 < mode or mode == 2:
                        d.close()
            c.stopRendering()
            c.setLayers([])
            c.close()
        if v != "none":
            assert utils.unloadPlugin("survey_tools")
        QApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        log("unloaded", app.taskManager().countActiveTasks())
    except BaseException:
        traceback.print_exc(file=diagnostics)
        diagnostics.flush()
        sys.exit(1)
    QTimer.singleShot(0, utils.iface.mainWindow().close)


QTimer.singleShot(300, probe)
