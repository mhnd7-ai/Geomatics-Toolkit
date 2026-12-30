"""Opt-in, profile-specific background refresh. Workers own their SQLite connections."""

import json
import sqlite3
import time
import weakref
from datetime import datetime

from qgis.core import QgsApplication, QgsTask
from qgis.PyQt import sip
from qgis.PyQt.QtCore import QTimer
from qgis.PyQt.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from .coverage_matrix import EDUCATION_MAP
from .coverage_refresh import FACILITY_METRICS, INDICATORS, NAMES, freshness, ledger, update
from .geo_store import default_root

PREFIX = "SurveyTools/worldRefresh/"
HOURS = (0, 24, 168, 720)


def status(root):
    path = root / "statistics.sqlite"
    if not path.exists():
        return [], []
    with ledger(path) as db:
        rows = [
            (json.loads(data), stamp, "")
            for data, stamp in db.execute("SELECT payload,checked FROM current")
        ]
        rows.extend(
            (json.loads(data), stamp, reason)
            for data, stamp, reason in db.execute(
                "SELECT payload,stamp,reason FROM revisions WHERE reason!='previous' ORDER BY rowid DESC LIMIT 200"
            )
        )
        last = db.execute(
            "SELECT failures FROM runs ORDER BY rowid DESC LIMIT 1"
        ).fetchone()
    return rows, json.loads(last[0]) if last else []


class Job(QgsTask):
    def __init__(self, panel, mode):
        super().__init__("Data freshness / تحديث البيانات", QgsTask.CanCancel)
        self.ref = weakref.ref(panel)
        self.root = panel.root
        self.cache = panel.cache
        self.mode = mode
        self.iso, self.metric = panel.filters() if mode == "selected" else ("", "")
        if mode == "scheduled":
            self.iso, self.metric = panel.schedule_scope()
        self.offline = panel.offline.isChecked()
        self.result = None
        self.problem = ""

    def check(self):
        if self.isCanceled():
            raise InterruptedError

    def run(self):
        try:
            if self.mode != "read":
                self.result = update(
                    self.root,
                    self.cache,
                    self.check,
                    self.iso,
                    self.metric,
                    self.mode != "scheduled",
                    self.offline,
                )
            self.check()
            self.rows, self.failures = status(self.root)
            return True
        except InterruptedError:
            self.problem = "Cancelled / تم الإلغاء"
        except (OSError, ValueError, sqlite3.Error) as exc:
            self.problem = (
                type(exc).__name__
                + " · check storage and source / راجع التخزين والمصدر"
            )
        return False

    def finished(self, ok):
        owner = self.ref()
        if owner is not None and not sip.isdeleted(owner) and owner.job is self:
            owner.complete(self, ok)


class Freshness(QDialog):
    def __init__(self, parent, root, settings):
        super().__init__(parent)
        self.job = None
        self.settings = settings
        self.root = root / "world"
        self.cache = default_root()
        self.rows = []
        self.setWindowTitle("Data freshness | حداثة البيانات")
        self.resize(980, 560)
        layout = QVBoxLayout(self)
        filters = QHBoxLayout()
        layout.addLayout(filters)
        self.country = QComboBox()
        self.country.addItem("All countries / كل الدول", "")
        for code in sorted(NAMES):
            self.country.addItem(code + " · " + NAMES[code], code)
        self.indicator = QComboBox()
        self.indicator.addItem("All indicators / كل المؤشرات", "")
        for metric in INDICATORS:
            text = "Facility counts / حصر المنشآت" if metric == "facility_counts" else metric.replace("_", " ")
            self.indicator.addItem(text, metric)
        self.schedule = QComboBox()
        self.schedule.addItems(
            [
                "Schedule off / معطل",
                "Daily / يومي",
                "Weekly / أسبوعي",
                "Monthly (30 days) / شهري",
            ]
        )
        self.schedule.setCurrentIndex(
            next(
                (
                    i
                    for i, h in enumerate(HOURS)
                    if str(h) == str(settings.value(PREFIX + "hours", 0))
                ),
                0,
            )
        )
        self.offline = QCheckBox("Offline / بلا اتصال")
        self.offline.setChecked(str(settings.value(PREFIX + "offline", 0)) == "1")
        for field in (self.country, self.indicator, self.schedule, self.offline):
            filters.addWidget(field)
        self.schedule_selected = QCheckBox("Schedule selected scope only / جدولة الاختيار فقط")
        self.schedule_selected.setChecked(str(settings.value(PREFIX + "selected", 0)) == "1")
        if self.schedule_selected.isChecked():
            for box, key in ((self.country, "iso"), (self.indicator, "metric")):
                index = box.findData(settings.value(PREFIX + key, ""))
                if index < 0:
                    self.schedule.setCurrentIndex(0)
                else:
                    box.setCurrentIndex(index)
        layout.addWidget(self.schedule_selected)
        self.notice = QLabel()
        self.notice.setWordWrap(True)
        layout.addWidget(self.notice)
        self.next_label = QLabel()
        layout.addWidget(self.next_label)
        self.page = 0
        pager = QHBoxLayout()
        self.page_label = QLabel()
        for step, caption in ((-1, "Previous / السابق"), (1, "Next / التالي")):
            button = QPushButton(caption)
            button.clicked.connect(lambda _, n=step: self.display(navigate=n))
            pager.addWidget(button)
        pager.addWidget(self.page_label)
        layout.addLayout(pager)
        self.table = QTableWidget(0, 10)
        self.table.setHorizontalHeaderLabels(
            [
                "Country / الدولة",
                "Area / المنطقة",
                "Indicator / المؤشر",
                "Value / القيمة",
                "Year / السنة",
                "Latest verified / آخر سنة معتمدة",
                "Age / العمر",
                "Publisher / الناشر",
                "Checked / الفحص",
                "Status / الحالة",
            ]
        )
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        layout.addWidget(self.table)
        actions = QHBoxLayout()
        layout.addLayout(actions)
        self.buttons = []
        for text, mode in (
            ("Update all / تحديث الكل", "all"),
            ("Update selection / تحديث المحدد", "selected"),
            ("Reload status / عرض الحالة", "read"),
        ):
            button = QPushButton(text)
            button.clicked.connect(lambda _, m=mode: self.launch(m))
            self.buttons.append(button)
            actions.addWidget(button)
        self.cancel = QPushButton("Cancel / إلغاء")
        actions.addWidget(self.cancel)
        self.cancel.clicked.connect(self.stop)
        self.country.currentIndexChanged.connect(self.display)
        self.indicator.currentIndexChanged.connect(self.display)
        self.schedule.currentIndexChanged.connect(self.configure)
        self.offline.toggled.connect(self.configure)
        self.schedule_selected.toggled.connect(self.configure)
        for box in (self.country, self.indicator):
            box.currentIndexChanged.connect(self.scope_changed)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(60000)
        self.startup = QTimer(self)
        self.startup.setSingleShot(True)
        self.startup.timeout.connect(self.tick)
        self.startup.start(0)

    def filters(self):
        return self.country.currentData(), self.indicator.currentData()

    def schedule_scope(self):
        return self.filters() if self.schedule_selected.isChecked() else ("", "")

    def scope_changed(self):
        if self.schedule_selected.isChecked():
            self.configure()

    def configure(self):
        iso, metric = self.schedule_scope()
        self.settings.setValue(PREFIX + "selected", int(self.schedule_selected.isChecked()))
        self.settings.setValue(PREFIX + "iso", iso)
        self.settings.setValue(PREFIX + "metric", metric)
        self.settings.setValue(PREFIX + "hours", HOURS[self.schedule.currentIndex()])
        self.settings.setValue(PREFIX + "offline", int(self.offline.isChecked()))
        self.settings.setValue(PREFIX + "next", 0)
        if self.offline.isChecked():
            self.stop()
        self.show_next()

    def show_next(self):
        try:
            due = float(self.settings.value(PREFIX + "next", 0))
            label = (
                datetime.fromtimestamp(due).isoformat(timespec="minutes")
                if due > 0
                else "Due / مستحق"
            )
        except (TypeError, OSError, OverflowError, ValueError):
            due, label = 0, "Due / مستحق"
        if not self.schedule.currentIndex() or self.offline.isChecked():
            label = "Off / معطل"
        scope = " / ".join(filter(None, self.schedule_scope())) or "All / الكل"
        self.next_label.setText("Next check / الفحص القادم · " + label + " · " + scope)
        return due

    def tick(self):
        if (
            self.schedule.currentIndex()
            and not self.offline.isChecked()
            and self.show_next() <= time.time()
            and not self.job
        ):
            self.launch("scheduled")

    def open_status(self):
        self.show()
        self.raise_()
        self.show_next()
        self.launch("read")

    def launch(self, mode):
        if self.job:
            return
        self.notice.setText("Checking / جارٍ الفحص")
        for button in self.buttons:
            button.setEnabled(False)
        self.job = Job(self, mode)
        QgsApplication.taskManager().addTask(self.job)

    def complete(self, job, ok):
        self.job = None
        for button in self.buttons:
            button.setEnabled(True)
        if (job.mode == "scheduled" and (job.iso, job.metric) == self.schedule_scope()
                and self.schedule.currentIndex() and not self.offline.isChecked()):
            hours = (
                HOURS[self.schedule.currentIndex()] if ok and not job.failures else 1
            )
            self.settings.setValue(PREFIX + "next", time.time() + hours * 3600)
        self.show_next()
        if not ok:
            self.notice.setText(job.problem or "Stopped / توقف")
            return
        self.rows = sorted(job.rows, key=lambda x: not bool(x[2]))
        state = (
            "Retained prior data / تم الاحتفاظ بالسابق"
            if job.failures
            else "No source errors / لا أخطاء مصادر"
        )
        if job.result:
            state += f" · Updated / تحديث {job.result['changed']} · Review / مراجعة {job.result['review']}"
        if job.result and job.result.get("sources") == 0 and not job.failures:
            state = "No matching source / لا يوجد مصدر مطابق"
        self.notice.setText(state + " · " + str(len(job.failures)))
        self.notice.setToolTip(
            "\n".join(f["url"].split("/")[2] + " " + f["reason"] for f in job.failures)
        )
        self.display()

    def display(self, *args, navigate=0):
        iso, metric = self.filters()
        rows = [
            x
            for x in self.rows
            if (not iso or x[0]["iso3"] == iso)
            and (
                not metric
                or x[0]["indicator"] == metric
                or (metric == "facility_counts" and x[0]["indicator"] in FACILITY_METRICS
                    and (x[0]["iso3"] == "PHL" or x[0]["indicator"] not in
                         ("hospitals", "public_hospitals", "private_hospitals")))
                or (metric == "mapped_education" and x[0]["indicator"] in EDUCATION_MAP)
                or metric == "mapped"
                and x[0]["indicator"].startswith("osm_") and x[0]["indicator"] not in EDUCATION_MAP
            )
        ]
        accepted = {
            (r["iso3"], r["area"], r["indicator"]): r["observation_year"]
            for r, _, why in rows
            if not why
        }
        pages = max(1, (len(rows) + 149) // 150)
        self.page = max(0, min(pages - 1, self.page + navigate)) if navigate else 0
        self.page_label.setText(f"{self.page + 1} / {pages} · {len(rows)}")
        rows = rows[self.page * 150 : (self.page + 1) * 150]
        self.table.setRowCount(len(rows))
        for i, (r, stamp, why) in enumerate(rows):
            year = r["observation_year"]
            age = freshness(year)
            if year:
                age += f" ({datetime.now().year - year})"
            for j, v in enumerate(
                (
                    r["iso3"],
                    r["area"],
                    r["indicator"],
                    r["value"],
                    year or "—",
                    accepted.get((r["iso3"], r["area"], r["indicator"])) or "—",
                    age,
                    r["publisher"],
                    stamp[:16],
                    ("Review / مراجعة " + why) if why else r["validation_status"],
                )
            ):
                item = QTableWidgetItem(str(v))
                item.setToolTip(str(v))
                self.table.setItem(i, j, item)

    def stop(self):
        if self.job:
            self.job.cancel()

    def unload(self):
        self.startup.stop()
        self.timer.stop()
        self.stop()
        self.job = None
        self.close()
        self.deleteLater()
