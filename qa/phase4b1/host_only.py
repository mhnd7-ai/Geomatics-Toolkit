"""No plugin. Use only with a new empty QGIS Desktop profile."""

import faulthandler
import traceback
from qgis.core import QgsApplication, QgsTask
from qgis.PyQt.QtCore import QTimer
from qgis import utils

faulthandler.enable()


class Probe(QgsTask):
    def run(self):
        print("Entered worker", flush=True)
        try:
            empty = not QgsApplication.authManager().configIds()
            print("Worker completed", empty, flush=True)
            return empty
        except Exception:
            traceback.print_exc()
            return False

    def finished(self, ok):
        print("empty profile worker", ok, flush=True)
        QTimer.singleShot(0, utils.iface.mainWindow().close)


def run():
    faulthandler.dump_traceback_later(14, repeat=False)
    print("Starting empty profile task", flush=True)
    try:
        assert "survey_tools" not in utils.plugins
        manager = QgsApplication.authManager()
        print("Ready", flush=True)
        assert not manager.configIds()
        print("Submitting", flush=True)
        QgsApplication.taskManager().addTask(Probe("empty profile"))
    except Exception:
        traceback.print_exc()
        QTimer.singleShot(0, utils.iface.mainWindow().close)


QTimer.singleShot(300, run)
