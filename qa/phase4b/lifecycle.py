"""Run in an isolated profile with the candidate installed using qgis --code."""

import os
import traceback
from pathlib import Path
from qgis import utils
from qgis.PyQt import sip
from qgis.PyQt.QtCore import QEvent, QTimer
from qgis.PyQt.QtWidgets import QApplication
from qgis.core import QgsApplication, QgsGeometry


def probe():
    try:
        utils.updateAvailablePlugins()
        for i in range(20):
            assert utils.loadPlugin("survey_tools")
            assert utils.startPlugin("survey_tools")
            plugin = utils.plugins["survey_tools"]
            plugin.globe_action.trigger()
            d = plugin.studio
            assert d.isVisible()
            d.custom.setChecked(True)
            d.pick(QgsGeometry.fromWkt("POLYGON((-1 0, 0 0, 0 1, -1 1, -1 0))"))
            assert len(d.rows) == 1
            app = QgsApplication.instance()
            app.processEvents()
            d.map.canvas.waitWhileRendering()
            d.close()
            plugin.globe_action.trigger()
            assert d.isVisible()
            d.submit("dispose", lambda check, p: check(), lambda _: None)
            assert utils.unloadPlugin("survey_tools")
            QApplication.sendPostedEvents(None, QEvent.DeferredDelete)
            app.processEvents()
            assert sip.isdeleted(d)
            assert not app.processingRegistry().algorithmById(
                "surveytools:geo_boundary"
            )
            print("disposed", i + 1, flush=True)
        Path(os.environ["LIFECYCLE_RESULT"]).write_text(
            "20 plugin unloads with pending job, dialog destruction and registry removal\n"
        )
    except BaseException:
        traceback.print_exc()
        os._exit(1)
    QTimer.singleShot(0, utils.iface.mainWindow().close)


QTimer.singleShot(300, probe)
