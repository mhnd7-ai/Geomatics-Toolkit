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
def until(fn):
    end = time.monotonic() + 6
    while not fn():
        app.processEvents()
        app.sendPostedEvents(None, QEvent.DeferredDelete)
        time.sleep(0.002)
        assert time.monotonic() < end
mgr = app.taskManager()

import gc, resource
late=[]
def cycle(i):
    p=survey_tools.classFactory(Iface())
    p.initGui()
    p.global_atlas()
    d=p.studio
    d.custom.setChecked(True)
    d.pick(QgsGeometry.fromWkt('POLYGON((-1 0,0 0,0 1,-1 1,-1 0))'))
    d.map.canvas.refresh()
    started, ended=threading.Event(), threading.Event()
    def work(check, report):
        started.set()
        try:
            for k in range(300):
                check()
                time.sleep(0.005)
        finally:
            ended.set()
    d.submit('C',work,late.append)
    until(started.is_set)
    if i%2: d.close()
    p.unload()
    until(lambda: ended.is_set() and sip.isdeleted(d) and mgr.countActiveTasks()==0)
    assert not late
for i in range(1,101):
    cycle(i)
    if i==1 or i%10==0:
        gc.collect()
        print(Qgis.QGIS_VERSION,i,open('/proc/self/statm').read().split()[1],resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,flush=True)
app.exitQgis()
