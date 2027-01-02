"""Stock QGIS comparison only. Use --noplugins --code with an isolated profile."""

import os
import threading
import traceback
from pathlib import Path

from qgis.core import (
    Qgis,
    QgsApplication,
    QgsMapRendererParallelJob,
    QgsMapSettings,
    QgsProject,
    QgsTask,
    QgsVectorLayer,
)
from qgis.PyQt.QtCore import QSize, QTimer

from qgis import utils


def exercise(log):
    project = QgsProject.instance()
    layer = project.addMapLayer(
        QgsVectorLayer("Point?crs=EPSG:4326", "control", "memory")
    )
    settings = QgsMapSettings()
    settings.setLayers([layer])
    settings.setExtent(utils.iface.mapCanvas().extent())
    settings.setOutputSize(QSize(800, 600))
    started, release = threading.Event(), threading.Event()

    # Only in a disposable, explicitly selected auth directory.
    auth = None
    if os.environ.get("QA_AUTH_CONTROL"):
        assert (
            Path(QgsApplication.qgisAuthDatabaseFilePath())
            .resolve()
            .is_relative_to(Path(os.environ["QA_EVIDENCE"]).resolve())
        )
        auth = QgsApplication.authManager()
        assert not auth.availableAuthMethodConfigs()

    def work(task):
        if auth is not None:
            assert not auth.availableAuthMethodConfigs()
            print("Worker empty auth read", file=log, flush=True)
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
    print("Render and task cancellation finished", file=log, flush=True)


def control():
    with (Path(os.environ["QA_EVIDENCE"]) / "control.txt").open("x") as log:
        try:
            assert (
                QgsApplication.processingRegistry().providerById("surveytools") is None
            )
            print(Qgis.QGIS_VERSION, file=log)
            exercise(log)
            print("CONTROL_DONE", file=log)
        except BaseException:
            traceback.print_exc(file=log)
            raise
        finally:
            QTimer.singleShot(0, utils.iface.mainWindow().close)


if __name__ != "shared_workload":
    QTimer.singleShot(300, control)
