"""Stock QGIS comparison only. Use --noplugins --code with an isolated profile."""
import os
import threading
import traceback
from pathlib import Path

from qgis import utils
from qgis.core import (Qgis, QgsApplication, QgsProject, QgsVectorLayer, QgsTask,
                       QgsMapRendererParallelJob, QgsMapSettings)
from qgis.PyQt.QtCore import QSize, QTimer


def control():
    with (Path(os.environ["QA_EVIDENCE"]) / "control.txt").open("x") as log:
        try:
            assert QgsApplication.processingRegistry().providerById("surveytools") is None
            print(Qgis.QGIS_VERSION, file=log)
            project = QgsProject.instance()
            layer = project.addMapLayer(QgsVectorLayer("Point?crs=EPSG:4326", "control", "memory"))
            settings = QgsMapSettings()
            settings.setLayers([layer])
            settings.setExtent(utils.iface.mapCanvas().extent())
            settings.setOutputSize(QSize(800, 600))
            started, release = threading.Event(), threading.Event()

            def work(task):
                started.set()
                return release.wait(10) and not task.isCanceled()

            task = QgsTask.fromFunction("control", work)
            QgsApplication.taskManager().addTask(task)
            assert started.wait(10)
            job = QgsMapRendererParallelJob(settings)
            job.start()
            task.cancel()
            release.set()
            assert task.waitForFinished(10000)
            job.waitForFinished()
            assert not job.renderedImage().isNull()
            del job, settings
            project.clear()
            project.setDirty(False)
            print("CONTROL_DONE", file=log)
        except BaseException:
            traceback.print_exc(file=log)
    QTimer.singleShot(0, utils.iface.mainWindow().close)


QTimer.singleShot(300, control)
