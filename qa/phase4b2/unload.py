"""Run in a fresh PyQGIS process with an isolated HOME and the extracted ZIP on PYTHONPATH."""
import os, sys, time, threading
from qgis.core import QgsApplication, Qgis, QgsGeometry
from qgis.PyQt.QtWidgets import QMainWindow
from qgis.PyQt.QtCore import QEvent
from qgis.PyQt import sip
import survey_tools
app = QgsApplication([], True)
app.setPrefixPath(os.environ['QGIS_PREFIX_PATH'], True)
app.initQgis()
win = QMainWindow()

class Iface:

    def mainWindow(self):
        return win

    def addPluginToMenu(self, *a):
        pass

    def removePluginMenu(self, *a):
        pass
p = survey_tools.classFactory(Iface())
p.initGui()
p.global_atlas()
d = p.studio
d.custom.setChecked(True)
d.pick(QgsGeometry.fromWkt('POLYGON((-1 0,0 0,0 1,-1 1,-1 0))'))
d.map.canvas.refresh()

def until(fn):
    end = time.monotonic() + 6
    while not fn():
        app.processEvents()
        app.sendPostedEvents(None, QEvent.DeferredDelete)
        time.sleep(0.002)
        assert time.monotonic() < end
mgr = app.taskManager()
until(lambda: d.job is None and mgr.countActiveTasks() == 0)
case = sys.argv[1]
assert case in ('idle', 'done', 'cancel', 'replace', 'slow')
started = threading.Event()
ended = threading.Event()

def work(check, report):
    started.set()
    try:
        for i in range(5):
            check()
            time.sleep(0.65 if case == 'slow' else 0.1)
    finally:
        ended.set()
if case != 'idle':
    d.submit('B', work, lambda _: None)
    until(started.is_set)
    if case == 'replace':
        d.submit('new', lambda check, p: check(), lambda _: None)
    if case == 'done':
        until(lambda: d.job is None and ended.is_set() and (mgr.countActiveTasks() == 0))
print('B before', mgr.countActiveTasks(), started.is_set() and (not ended.is_set()), flush=True)
p.unload()
app.sendPostedEvents(None, QEvent.DeferredDelete)
print('B', Qgis.QGIS_VERSION, case, 'total', mgr.countActiveTasks(), 'worker_running', started.is_set() and (not ended.is_set()), 'dialog_deleted', sip.isdeleted(d), flush=True)
if case == 'slow':
    assert not sip.isdeleted(d) and (not ended.is_set())
    until(lambda: ended.is_set() and sip.isdeleted(d))
    app.sendPostedEvents(None, QEvent.DeferredDelete)
assert sip.isdeleted(d) and (case == 'idle' or ended.is_set())
print('B drained', ended.is_set(), mgr.countActiveTasks(), flush=True)
app.exitQgis()
print('B exitQgis returned', flush=True)
