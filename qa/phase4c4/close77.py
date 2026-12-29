"""Desktop QA only. Answer only the documented non-destructive exit question."""
import os
import runpy
import time

from qgis import utils
from qgis.core import QgsApplication
from qgis.PyQt.QtCore import QTimer
from qgis.PyQt.QtWidgets import QApplication, QMessageBox


def retry_exit():
    if QgsApplication.taskManager().countActiveTasks():
        QTimer.singleShot(100, retry_exit)
        return
    print("EXIT77_RETRY idle", time.monotonic(), flush=True)
    utils.iface.mainWindow().close()


def observe():
    dialog = QApplication.activeModalWidget()
    if (isinstance(dialog, QMessageBox) and dialog.windowTitle() == "Active Tasks"
            and dialog.standardButtons() == (QMessageBox.Yes | QMessageBox.No)
            and "canceling these active tasks" in dialog.text()):
        print("EXIT77_PROMPT", repr(dialog.text()), time.monotonic(), flush=True)
        dialog.button(QMessageBox.No).click()
        QTimer.singleShot(0, retry_exit)
    QTimer.singleShot(100, observe)


QTimer.singleShot(100, observe)
runpy.run_path(os.environ["ATLAS_PROBE"])
