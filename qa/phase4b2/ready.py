"""Let unrelated QGIS startup tasks settle before starting the measured probe."""
import os
import runpy
import time

from qgis.core import QgsApplication
from qgis.PyQt.QtCore import QTimer

deadline = time.monotonic() + 20


def launch():
    tasks = QgsApplication.taskManager().activeTasks()
    if tasks:
        if time.monotonic() >= deadline:
            print("Startup tasks still active", [t.description() for t in tasks], flush=True)
            return
        QTimer.singleShot(100, launch)
        return
    runpy.run_path(os.environ["ATLAS_PROBE"])


QTimer.singleShot(1500, launch)
