"""Matched native task turnover control without Survey Tools, disposable profiles only."""

import faulthandler
from qgis import utils
from qgis.core import QgsApplication, QgsTask, QgsVectorLayer, QgsGeometry, QgsFeature
from qgis.gui import QgsMapCanvas
from qgis.PyQt.QtCore import QTimer

faulthandler.enable()


class Work(QgsTask):
    def run(self):
        print("worker start", flush=True)
        for i in range(500):
            if self.isCanceled():
                return False
            QgsGeometry.fromWkt("POINT(0 1)").buffer(1, 8)
        return True


def run():
    app = QgsApplication.instance()
    assert "survey_tools" not in utils.plugins
    layer = QgsVectorLayer("Polygon?crs=EPSG:4326", "control", "memory")
    f = QgsFeature()
    f.setGeometry(QgsGeometry.fromWkt("POLYGON((-1 0,0 0,0 1,-1 1,-1 0))"))
    assert layer.dataProvider().addFeatures([f] * 500)[0]
    c = QgsMapCanvas()
    c.setLayers([layer])
    c.setExtent(layer.extent())
    c.show()
    for i in range(3):
        c.refresh()
        task = Work("control")
        task.begun.connect(task.cancel)
        app.taskManager().addTask(task)
        app.processEvents()
    c.stopRendering()
    c.setLayers([])
    c.close()
    print("unloaded", app.taskManager().countActiveTasks(), flush=True)
    QTimer.singleShot(0, utils.iface.mainWindow().close)


QTimer.singleShot(300, run)
