"""Desktop-only probe. Use --code in a disposable, isolated profile."""

import faulthandler
import resource
import sys
import time
import traceback
from qgis import utils
from qgis.PyQt import sip
from qgis.PyQt.QtCore import QEvent, QTimer, QEventLoop
from qgis.PyQt.QtWidgets import QApplication
from qgis.core import QgsApplication, QgsGeometry

faulthandler.enable()


def wait_until(condition):
    end = time.monotonic() + 12
    while not condition():
        QApplication.processEvents(QEventLoop.AllEvents, 10)
        assert time.monotonic() < end, "event deadline"


def failure(check, progress):
    raise ValueError("Injected HTTP 502")


def pending(check, progress):
    while True:
        check()
        time.sleep(0.003)


def probe():
    try:
        utils.updateAvailablePlugins()
        manager = QgsApplication.taskManager()
        late = []
        for i in range(50):
            assert utils.loadPlugin("survey_tools") and utils.startPlugin(
                "survey_tools"
            )
            plugin = utils.plugins["survey_tools"]
            for x in (0, 2):
                plugin.globe_action.trigger()
                d = plugin.studio
                d.custom.setChecked(True)
                d.pick(
                    QgsGeometry.fromWkt(
                        f"POLYGON(({x} 0,{x} 1,{x + 1} 1,{x + 1} 0,{x} 0))"
                    )
                )
                d.map.canvas.refresh()
                QApplication.processEvents()
                d.offline.setChecked(False)
                d.offline.setChecked(True)
                if x == 0:
                    if i < 20:
                        d.submit("injected", failure, late.append)
                        wait_until(lambda: d.job is None)
                        assert d.log[-1]["status"] == "failed"
                        success = []
                        d.submit("recovery", lambda check, p: 1, success.append)
                        wait_until(lambda: d.job is None)
                        assert success == [1]
                    d.close()
                    assert not d.map.canvas.layers()
            d.submit("owned-pending", pending, late.append)
            wait_until(lambda: d.job and d.job.isActive())
            d.map.canvas.refresh()
            QApplication.processEvents()
            drawing = d.map.canvas.isDrawing()
            start = time.monotonic()
            assert utils.unloadPlugin("survey_tools")
            QApplication.sendPostedEvents(None, QEvent.DeferredDelete)
            wait_until(
                lambda: (
                    not any(
                        t.description() == "owned-pending"
                        for t in manager.activeTasks()
                    )
                )
            )
            assert sip.isdeleted(d) and not late
            assert not QgsApplication.processingRegistry().algorithmById(
                "surveytools:geo_boundary"
            )
            print(
                "cycle",
                i + 1,
                "drawing",
                drawing,
                "unload_to_idle_ms",
                round((time.monotonic() - start) * 1000, 2),
                "rss_kib",
                resource.getrusage(0).ru_maxrss,
                flush=True,
            )
    except BaseException:
        traceback.print_exc()
        sys.exit(1)
    QTimer.singleShot(0, utils.iface.mainWindow().close)


QTimer.singleShot(300, probe)
