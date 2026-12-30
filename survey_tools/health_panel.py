"""Profile-scoped, opt-in refresh while QGIS is open."""
import re
import time
import weakref
from qgis.PyQt import sip
from qgis.PyQt.QtCore import QTimer, QSettings, QUrl
from qgis.PyQt.QtGui import QColor, QDesktopServices
from qgis.PyQt.QtWidgets import (QComboBox,QDialog,QLabel,QPushButton,QTableWidget,QTableWidgetItem,
                                 QVBoxLayout,QHBoxLayout,QAbstractItemView,QHeaderView)
from qgis.core import QgsApplication,QgsTask

from .source_monitor import EDITIONS, due, key, read_state, update
from .geo_store import default_root
from .resilience import summary

PREFIX = "SurveyTools/censusMonitor/"
HOURS = (0,6,24,168)


class Refresh(QgsTask):
    def __init__(self,panel,scope):
        super().__init__("Census update / تحديث التعداد · "+key(scope),QgsTask.CanCancel)
        self.panel = weakref.ref(panel)
        self.root = panel.root
        self.scope = scope

    def check(self):
        if self.isCanceled():
            raise InterruptedError

    def run(self):
        try:
            self.check()
            update(self.root,self.scope,self.check)
            return True
        except Exception:
            return False

    def finished(self,ok):
        panel = self.panel()
        if panel is not None and not sip.isdeleted(panel) and panel.job is self:
            panel.job = None
            panel.refresh()
            if not ok:
                panel.notice.setText("Stopped or busy / توقف الفحص أو المصدر مشغول")


class HealthPanel(QDialog):
    def __init__(self,parent,root=None,settings=None):
        super().__init__(parent)
        self.root = root if root is not None else default_root().parent/"census-monitor-v1"
        self.settings = settings if settings is not None else QSettings()
        self.job = None
        self.next_scope = 0
        self.scopes = list(EDITIONS)
        self.setWindowTitle("Source health | حالة المصادر")
        self.resize(1020,580)
        layout = QVBoxLayout(self)
        self.notice = QLabel()
        layout.addWidget(self.notice)
        self.table = QTableWidget(len(self.scopes),6)
        self.table.setHorizontalHeaderLabels(["Source / المصدر","Status / الحالة","Year / السنة",
            "Areas / المناطق","Checked / آخر فحص","Every / التكرار"])
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.table)
        for i,s in enumerate(self.scopes):
            self.table.setItem(i,0,QTableWidgetItem(EDITIONS[s][0]+" · "+str(s[2])))
            box = QComboBox()
            box.addItems(["Off / إيقاف","6 h / ساعات","Daily / يومي","Weekly / أسبوعي"])
            value = self.settings.value(PREFIX+key(s),"0")
            box.setCurrentIndex(next((j for j,h in enumerate(HOURS) if str(h)==str(value)),0))
            box.currentIndexChanged.connect(lambda j,k=s:self.settings.setValue(PREFIX+key(k),HOURS[j]))
            self.table.setCellWidget(i,5,box)
        self.table.selectRow(0)
        row = QHBoxLayout()
        self.start = QPushButton("Update selected / تحديث المحدد")
        self.stop = QPushButton("Cancel / إلغاء")
        self.open_result = QPushButton("Open snapshot / فتح النسخة")
        for button in (self.start,self.stop,self.open_result):
            row.addWidget(button)
        from .freshness_panel import Freshness
        self.statistics = Freshness(self, self.root, self.settings)
        self.world_button = QPushButton("Data freshness / حداثة البيانات")
        self.world_button.clicked.connect(self.statistics.open_status)
        row.addWidget(self.world_button)
        layout.addLayout(row)
        footer = QLabel("Census tables only. Schedules run while QGIS is open.  |  تحديث جداول السكان فقط أثناء تشغيل QGIS")
        footer.setWordWrap(True)
        layout.addWidget(footer)
        self.start.clicked.connect(lambda:self.launch(self.table.currentRow()))
        self.stop.clicked.connect(self.cancel)
        self.open_result.clicked.connect(self.open_folder)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(60000)
        self.refresh()

    def refresh(self):
        counts = summary()
        self.notice.setText("Session events / أحداث الجلسة · "+str(counts["events"])+"     "+
                            "Recovered / تعافٍ · "+str(sum(n for k,n in counts["totals"].items() if k.startswith("recovered_"))))
        self.start.setEnabled(self.job is None)
        self.stop.setEnabled(self.job is not None)
        for i,s in enumerate(self.scopes):
            state = read_state(self.root/key(s))
            status = state.get("status","—")
            if state.get("active") and state.get("freshness") != "catalogue match":
                status += " · freshness unknown / حداثة غير مؤكدة"
            if self.job and self.job.scope==s:
                status = "Updating / تحديث"
            stamp = state.get("checked")
            date = time.strftime("%Y-%m-%d %H:%M",time.localtime(stamp)) if type(stamp)==int and 0<stamp<4102444800 else "—"
            for j,value in enumerate((status,state.get("year","—"),state.get("regions","—"),date),1):
                cell = QTableWidgetItem(str(value))
                if j==1:
                    color = {"live":"#008569","failed":"#ca4046","alternative":"#1681bc","—":"#808080"}.get(str(value),"#bc7715")
                    cell.setForeground(QColor(color))
                    cell.setToolTip("Fault / العطل · "+str(state.get("fault","—"))+"   Signal / سنة المصدر · "+str(state.get("signal","—")))
                self.table.setItem(i,j,cell)

    def tick(self):
        if self.job:
            return
        now = time.time()
        for offset in range(len(self.scopes)):
            i = (self.next_scope + offset) % len(self.scopes)
            s = self.scopes[i]
            hours = HOURS[self.table.cellWidget(i,5).currentIndex()]
            if hours and due(read_state(self.root/key(s)),hours,now):
                self.next_scope = (i+1) % len(self.scopes)
                self.launch(i)
                return
        if self.isVisible():
            self.refresh()

    def launch(self,i):
        if self.job or i<0:
            return
        self.job = Refresh(self,self.scopes[i])
        self.refresh()
        QgsApplication.taskManager().addTask(self.job)

    def open_folder(self):
        i = self.table.currentRow()
        if i<0:
            return
        folder = self.root/key(self.scopes[i])
        name = read_state(folder).get("active")
        if isinstance(name,str) and re.fullmatch("v[0-9]{19}",name) and (folder/name).is_dir() and not (folder/name).is_symlink():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder/name)))
        else:
            self.notice.setText("No verified snapshot / لا توجد نسخة سليمة")

    def cancel(self):
        if self.job:
            self.job.cancel()

    def unload(self):
        self.statistics.unload()
        self.timer.stop()
        self.cancel()
        self.job = None
        self.hide()
        self.deleteLater()
