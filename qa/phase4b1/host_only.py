"""No plugin. Use a disposable, empty QGIS Desktop profile only."""

import faulthandler
from qgis.core import QgsApplication, QgsTask
from qgis.PyQt.QtCore import QTimer
from qgis import utils

faulthandler.enable()


def work(task):
    return not QgsApplication.authManager().configIds()


def finish(exc, ok=None):
    print("empty profile worker", ok, type(exc).__name__, flush=True)
    QTimer.singleShot(0, utils.iface.mainWindow().close)


def run():
    print("Starting empty profile task",flush=True)
    assert "survey_tools" not in utils.plugins
    QgsApplication.taskManager().addTask(
        QgsTask.fromFunction("empty profile", work, on_finished=finish)
    )


QTimer.singleShot(300, run)
