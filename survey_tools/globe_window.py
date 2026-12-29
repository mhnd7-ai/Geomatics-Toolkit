"""Profile-scoped QGIS Global Atlas Generator."""

import json, time, weakref, shutil, threading, hashlib
from pathlib import Path
from qgis.PyQt import sip
from qgis.PyQt.QtCore import (
    Qt,
    QStringListModel,
    QTimer,
    QSettings,
    QItemSelection,
    QItemSelectionModel,
    pyqtSignal,
)
from qgis.PyQt.QtWidgets import (
    QDialog,
    QMessageBox,
    QInputDialog,
    QFileDialog,
    QVBoxLayout,
    QListWidget,
    QListWidgetItem,
    QLabel,
)
from qgis.PyQt.QtGui import QKeySequence
from qgis.PyQt.QtWidgets import QShortcut
from qgis.core import (
    QgsApplication,
    QgsProject,
    QgsTask,
    QgsGeometry,
    QgsRectangle,
    QgsPointXY,
    QgsUnitTypes,
    QgsDatumTransform,
    QgsCoordinateTransform,
    QgsVectorLayer,
)
from .globe_ui import build, button, STEPS
from .globe import (
    fold,
    rank,
    decode,
    restore,
    PROFILE,
    SOURCES,
    REFERENCE,
    TAGS,
    GROUPS,
    LABELS,
    key,
)
from .globe_data import contacts, regions, inspect_cache, geom, record, archive, fields
from .globe_prepare import execute_groups
from .globe_prepare import envelope, coverage
from .geo_store import Cache, GeoError, default_root
from .geo_catalog import PROVIDERS, PLACES, OSM, recommend
from .geo_import import crs
from .geo_spatial import boxes
from .geo_budget import PROFILES

PREFIX = "SurveyTools/global-atlas/v1/"


class Job(QgsTask):
    notice = pyqtSignal(int, str, float)

    def __init__(self, owner, fn, title):
        super().__init__(title, QgsTask.CanCancel)
        self.owner = weakref.ref(owner)
        self.serial = owner.serial
        self.fn = fn
        self.hold = threading.Event()
        self.error = ""
        self.result = None
        self.last = 0.0
        self.notice.connect(owner.update_job, Qt.QueuedConnection)

    def check(self):
        while self.hold.is_set() and not self.isCanceled():
            time.sleep(0.05)
        if self.isCanceled():
            raise InterruptedError

    def report(self, text, n):
        self.check()
        if isinstance(text, int):
            if time.monotonic() - self.last < 0.1:
                return
            self.last = time.monotonic()
            text = f"{text:,} / {n or '?'} B"
            n = None
        self.notice.emit(self.serial, str(text), float(n if n is not None else -1))

    def run(self):
        try:
            self.check()
            self.result = self.fn(self.check, self.report)
            self.check()
            return True
        except Exception as e:
            from .geo_store import NetworkError, CacheMiss
            self.failure_kind = ("cache" if isinstance(e, CacheMiss) else
                                 "network" if isinstance(e, NetworkError) else "local/unknown")
            self.error = diagnostic(e)
            return False
        finally:
            self.fn = None

    def finished(self, success):
        owner = self.owner()
        if owner is None or sip.isdeleted(owner):
            return
        owner._retire(self.serial)
        if owner.serial == self.serial:
            owner.finish(success, self)


def diagnostic(exc):
    if isinstance(exc, OSError):
        return f"Storage or permissions / التخزين أو الصلاحيات ({exc.errno})"
    if isinstance(exc, (GeoError, ValueError)) and not any(
        s in str(exc) for s in ("://", "@", "\\", "/home/")
    ):
        return str(exc)[:200]
    return type(exc).__name__


class Dialog(QDialog):
    settled = pyqtSignal(bool)

    def __init__(self, parent=None, arabic=None, cache_root=None):
        super().__init__(parent)
        self.arabic = (
            not int(QSettings().value("SurveyTools/language", 0))
            if arabic is None
            else arabic
        )
        self.root = Path(cache_root or default_root())
        self.serial = 0
        self.closed = False
        self.disposed = False
        QgsApplication.instance().aboutToQuit.connect(self.dispose)
        self._owned = {}
        self._reaper = QTimer(self)
        self._reaper.setInterval(50)
        self._reaper.timeout.connect(self._prune_jobs)
        self.job = None
        self.last = None
        self.lastout = None
        self.countries = {}
        self.catalog = {}
        self.conditions = []
        self.recent_outputs = []
        self.outlines = []
        self.rows = []
        self.store = {}
        self.history = [[]]
        self.cursor = 0
        self.parents = []
        self.entries = []
        self.indices = []
        self.words = []
        self.log = []
        self.pending = None
        build(self)
        self.model = QStringListModel(self)
        self.regions.setModel(self.model)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(180)
        self.search.returnPressed.connect(self.remember_query)
        self.timer.timeout.connect(self.search_all)
        for w in (self.search, self.filter):
            w.textChanged.connect(lambda *_: self.timer.start())
        self.search.returnPressed.connect(self.search_all)
        for w in (self.scope, self.continent, self.subregion):
            w.currentIndexChanged.connect(self.country_list)
        self.country.currentIndexChanged.connect(self.changed)
        self.provider.currentIndexChanged.connect(self.changed)
        self.level.currentIndexChanged.connect(self.level_changed)
        self.regions.selectionModel().selectionChanged.connect(self.sync)
        self.regions.doubleClicked.connect(lambda *_: self.include())
        self.source.currentIndexChanged.connect(self.sources)
        self.cat_search.textChanged.connect(self.filter_types)
        self.nav.currentIndexChanged.connect(self.page)
        self.crs.crsChanged.connect(self.crs_changed)
        self.operation.currentIndexChanged.connect(self.recommend)
        self.profile.currentIndexChanged.connect(self.set_profile)
        self.offline.toggled.connect(self.switch_mode)
        self.clock = QTimer(self)
        self.clock.setInterval(500)
        self.clock.timeout.connect(self.tick)
        self.output.textChanged.connect(
            lambda _: (
                self.review.setPlainText(self.summary())
                if self.nav.currentIndex() == 6
                else None
            )
        )
        self.crs_changed()
        self.sources()
        self.set_profile()
        self.page(0)
        self.idle()
        self.sync()
        self.message(
            self.t(
                "Choose a catalog, a local layer or draw an area.",
                "اختار فهرس أو طبقة محلية أو ارسم نطاق.",
            )
        )
        for code, fn in [
            (QKeySequence.Find, self.search.setFocus),
            (QKeySequence.Undo, lambda: self.undo(-1)),
            (QKeySequence.Redo, lambda: self.undo(1)),
        ]:
            QShortcut(code, self, activated=fn)
        for name, en, ar in [
            ("country", "Country or territory", "الدولة أو الإقليم"),
            ("provider", "Boundary provider", "مصدر الحدود"),
            ("level", "Administrative level", "المستوى الإداري"),
            ("regions", "Regions", "المناطق"),
            ("source", "Feature source", "مصدر المعالم"),
            ("partition", "Output grouping", "تقسيم النتائج"),
            ("profile", "Memory profile", "ملف الذاكرة"),
            ("operation", "Measurement purpose", "غرض القياس"),
            ("categories", "Categories", "الفئات"),
        ]:
            w = getattr(self, name)
            w.setAccessibleName(self.t(en, ar))
            w.setAccessibleDescription(w.accessibleName())
            w.setToolTip(w.accessibleName())
        for b in self.findChildren(type(self.add)):
            b.setAutoDefault(False)

    def t(self, en, ar):
        return ar if self.arabic else en

    def message(self, s):
        self.info.setText(str(s)[:260])
        self.info.setToolTip(str(s))

    def settings(self, name, default):
        try:
            v = json.loads(QSettings().value(PREFIX + name, "null"))
            return v if isinstance(v, type(default)) else default
        except (TypeError, ValueError):
            return default

    def put(self, k, obj):
        QSettings().setValue(PREFIX + k, json.dumps(obj, ensure_ascii=False))

    def favorite(self, name, value):
        if not value:
            return
        ids = self.settings(name, [])
        if value in ids:
            ids.remove(value)
        else:
            ids.append(value)
        self.put(name, ids)
        self.message("★ " + str(len(ids)))

    def cache(self):
        return Cache(
            self.root,
            offline=self.offline.isChecked(),
            refresh=self.refresh.isChecked() and not self.offline.isChecked(),
            days=self.days.value(),
            max_stale_days=self.max_stale_days.value(),
            max_mb=self.max_mb.value(),
            download_mb=self.download_mb.value(),
        )

    def switch_mode(self):
        if self.job:
            self.cancel()
        self.refresh.setEnabled(not self.offline.isChecked())
        self.sources()

    def submit(self, title, fn, callback, execution=False):
        if self.closed or self.disposed:
            return
        if self.job:
            self.cancel()
        self.serial += 1
        self.started = time.monotonic()
        self.last = (title, fn, callback, execution)
        self.operation_name = title
        self.detail = ""
        self.is_execution = execution
        self.progress.setRange(0, 0)
        self.clock.start()
        self.pending = callback
        self.job = Job(self, fn, title)
        # Replaced jobs can outlive their UI generation.
        self._prune_jobs()
        self._owned[self.serial] = self.job
        self.pause.setEnabled(True)
        self.stop.setEnabled(True)
        self.start.setEnabled(False)
        self.stack.setEnabled(not execution)
        self.tick()
        QgsApplication.taskManager().addTask(self.job)

    def deferred(self, fn):
        """Job callback for UI that opens a nested event loop.

        Run it after QgsTask.finished() has returned, unless the dialog closed
        or another job replaced this one.
        """

        def schedule(result):
            serial = self.serial

            def run():
                if sip.isdeleted(self) or self.closed or self.serial != serial:
                    return
                try:
                    fn(result)
                except Exception as exc:
                    self.message(diagnostic(exc))

            QTimer.singleShot(0, run)

        return schedule

    def idle(self):
        self.clock.stop()
        self.pause.setText(self.t("Pause", "إيقاف مؤقت"))
        self.pause.setEnabled(False)
        self.stop.setEnabled(False)
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.start.setEnabled(True)
        self.stack.setEnabled(True)

    def update_job(self, serial, text, n):
        if self.job and self.serial == serial:
            self.detail = text
            if n >= 0:
                self.progress.setRange(0, 100)
                self.progress.setValue(int(n))
            elif self.progress.maximum() == 100:
                self.progress.setRange(0, 0)
            self.tick()

    def tick(self):
        self.message(
            f"{self.operation_name}   ·   {time.monotonic() - self.started:.1f}s   ·   {self.detail}   ·   "
            + self.t("ETA unavailable", "الوقت المتبقي غير معروف")
        )

    def pause_job(self):
        if not self.job:
            return
        if self.job.hold.is_set():
            self.job.hold.clear()
            self.pause.setText(self.t("Pause", "إيقاف مؤقت"))
        else:
            self.job.hold.set()
            self.pause.setText(self.t("Resume", "استئناف"))

    def cancel(self):
        if self.job:
            self.serial += 1
            if not sip.isdeleted(self.job):
                self.job.hold.clear()
                self.job.cancel()
            self.job = None
            self.pending = None
            self.idle()
            self.message(
                self.t(
                    "Cancellation requested. Native calls may finish first.",
                    "تم طلب الإلغاء. بعض العمليات الداخلية لازم تنتهي الأول.",
                )
            )
            self.log.append(dict(status="cancel requested"))

    def finish(self, ok, job):
        cb = self.pending
        self.job = None
        self.pending = None
        self.idle()
        error = job.error
        if ok:
            try:
                self.progress.setValue(100)
                self.message(self.t("Completed", "اكتمل"))
                cb(job.result)
            except Exception as exc:
                ok = False
                error = diagnostic(exc)
        if not ok:
            self.progress.setValue(0)
            self.message(
                self.t(
                    "Failed. Check inputs, cache or local alternatives. ",
                    "فشلت العملية. راجع المدخلات أو استخدم ملف محلي. ",
                )
                + error
            )
        self.log.append(
            dict(
                status="completed" if ok else "failed",
                duration_s=round(time.monotonic() - self.started, 2),
                error=error,
            )
        )
        if self.is_execution and hasattr(self, "current_source"):
            from datetime import datetime, timezone

            states = self.settings("states", {})
            history = states.setdefault(self.current_source, {})
            scope = self.current_scope
            history.pop(scope, None)
            outcome = getattr(job, "failure_kind", "local/unknown")
            if ok:
                routes = sorted({p["fallback"] for p in job.result if p.get("fallback")})
                outcome = "fallback " + ", ".join(routes) if routes else "prepared"
            history[scope] = outcome + " · " + datetime.now(timezone.utc).isoformat(timespec="seconds")
            while len(history) > 64:
                history.pop(next(iter(history)))
            self.put("states", states)
        self.settled.emit(ok)

    def retry(self):
        if self.last and not self.last[3]:
            self.submit(*self.last)
        else:
            root = Path(self.output.text())
            if root.is_absolute() and root.exists() and root.name:
                from uuid import uuid4

                fresh = root.with_name(root.name + "-" + uuid4().hex[:8])
                if not self.confirm(
                    self.t(
                        "Keep previous files and retry in ",
                        "احتفظ بالملفات وأعد المحاولة في ",
                    )
                    + str(fresh)
                ):
                    return
                self.output.setText(str(fresh))
            self.execute()

    def closeEvent(self, e):
        self.shutdown()
        super().closeEvent(e)

    def reject(self):
        self.shutdown()
        super().reject()

    def _prune_jobs(self):
        # A queued cancellation may skip finished(). Check wrappers on
        # the UI thread, without callbacks during native task destruction.
        for generation, job in list(self._owned.items()):
            if sip.isdeleted(job):
                self._retire(generation)
        if not self._owned and self._reaper.isActive():
            self._reaper.stop()
            self.deleteLater()

    def _retire(self, generation):
        self._owned.pop(generation, None)

    def unload(self):
        self.hide()
        self.dispose()
        if self._owned:
            self._reaper.start()
        else:
            self.deleteLater()

    def dispose(self):
        if self.disposed:
            return
        self.disposed = True
        self.shutdown()
        self.map.dispose()
        # One bounded budget across all generations, only on permanent
        # teardown. Never wait on unrelated tasks or spin the GUI loop.
        deadline = time.monotonic() + 0.25
        for generation, job in list(self._owned.items()):
            if sip.isdeleted(job):
                self._retire(generation)
                continue
            remaining = int((deadline - time.monotonic()) * 1000)
            if remaining > 0 and job.status() == QgsTask.Running:
                if job.waitForFinished(remaining):
                    self._retire(generation)

    def shutdown(self):
        if self.closed:
            return
        self.closed = True
        self.clock.stop()
        if self.rows:
            try:
                self.put("session", self.snapshot())
            except (ValueError, GeoError, KeyError):
                self.message(self.t("Cannot save session", "تعذر حفظ الجلسة"))
        self.timer.stop()
        self.cancel()
        self.serial += 1
        self.last = None
        # End nested loops of child dialogs before teardown continues.
        for child in self.findChildren(QDialog):
            child.reject()
        self.map.release()

    def showEvent(self, e):
        super().showEvent(e)
        if self.disposed:
            return
        self.closed = False
        self.map.resume()
        self.sync()

    def load_world(self):
        c = self.cache()
        self.submit(
            self.t("Catalog", "الفهرس"),
            lambda check, p: contacts(c, check, p),
            self.loaded,
        )

    def loaded(self, data):
        self.countries, self.outlines, errors = data
        for name, w in (("continent", self.continent), ("region", self.subregion)):
            w.blockSignals(True)
            w.clear()
            w.addItem(self.t("All", "الكل"))
            w.addItems(
                sorted({r[name] for r in self.countries.values() if r.get(name)})
            )
            w.blockSignals(False)
        self.country_list()
        self.set_entries(self.outlines)
        self.availability.setText(
            self.t(
                "Choose a territory or pick an outline",
                "اختار إقليم أو حدد على الخريطة",
            )
        )
        self.message(
            str(len(self.countries))
            + self.t(" catalog identifiers. ", " معرف بالفهرس. ")
            + " ".join(errors)
        )

    def country_list(self):
        old = self.country.currentData()
        candidates = []
        recents = self.settings("recent", [])
        for iso, v in self.countries.items():
            if self.scope.currentIndex() == 1 and iso not in recents:
                continue
            if self.scope.currentIndex() == 2 and iso not in self.settings(
                "country", []
            ):
                continue
            if (
                self.continent.currentIndex() > 0
                and v.get("continent") != self.continent.currentText()
            ):
                continue
            if (
                self.subregion.currentIndex() > 0
                and v.get("region") != self.subregion.currentText()
            ):
                continue
            title = (v.get("ar") if self.arabic else None) or v["name"]
            words = [fold(x) for x in [title, iso, v["name"], *v.get("aliases", [])]]
            candidates.append((title, iso, words))
        candidates.sort(
            key=lambda a: (
                recents.index(a[1]) if self.scope.currentIndex() == 1 else fold(a[0])
            )
        )
        self.country.blockSignals(True)
        self.country.clear()
        self.country.addItem(
            self.t("Choose country or territory", "اختار الدولة أو الإقليم"), None
        )
        matches = rank(self.search.text(), [v[2] for v in candidates], True)
        for i in matches:
            name, iso, _ = candidates[i]
            flag = "⚠ " if self.countries[iso].get("issues") else ""
            self.country.addItem(flag + name + " · " + iso, iso)
            v = self.countries[iso]
            self.country.setItemData(
                self.country.count() - 1,
                " · ".join(
                    [
                        v.get("region") or "—",
                        "geoBoundaries: " + ", ".join(v.get("levels", {})),
                        "Natural Earth: " + str(v.get("ne", "—"))[:12],
                        *v.get("issues", []),
                        *v.get("changes", [])[-3:],
                    ]
                ),
                Qt.ToolTipRole,
            )
        self.country.setCurrentIndex(max(0, self.country.findData(old)))
        self.country.blockSignals(False)
        if old != self.country.currentData():
            self.changed()

    def remember_query(self):
        s = self.search.text().strip()
        if s and s.isalpha() and len(s) <= 64:
            self.queries = ([s] + [v for v in getattr(self, "queries", []) if v != s])[
                : self.limit_history.value()
            ]
            from qgis.PyQt.QtWidgets import QCompleter

            popup = QCompleter(self.queries, self.search)
            popup.setCaseSensitivity(Qt.CaseInsensitive)
            self.search.setCompleter(popup)

    def search_all(self):
        self.timer.stop()
        self.country_list()
        self.filter_rows()

    def changed(self):
        self.cancel()
        self.parents = []
        self.level.blockSignals(True)
        self.level.clear()
        iso = self.country.currentData()
        source = self.boundary()
        info = self.countries.get(iso, {})
        if iso:
            self.put(
                "recent",
                ([iso] + [i for i in self.settings("recent", []) if i != iso])[
                    : self.limit_history.value()
                ],
            )
        if source == "gb":
            for k, v in sorted(info.get("levels", {}).items()):
                if k[3:].isdigit():
                    self.level.addItem(k + " · " + (v.get("term") or ""), int(k[3:]))
        elif source == "ne" and iso:
            if info.get("ne"):
                self.level.addItem("ADM0", 0)
            self.level.addItem("ADM1", 1)
        elif source == "hdx" and iso == PROVIDERS["hdx"].coverage:
            for i in range(4):
                self.level.addItem("ADM" + str(i), i)
        elif source == "local":
            self.level.addItem(self.t("Local", "محلي"), 0)
        self.level.blockSignals(False)
        self.level_changed()

    def level_changed(self):
        self.cancel()
        self.filter.clear()
        self.fetch.setEnabled(self.level.currentIndex() >= 0)
        self.crumb.setText(
            " › ".join(
                [self.country.currentData() or "🌐"] + [r["name"] for r in self.parents]
            )
        )
        v = (
            self.countries.get(self.country.currentData(), {})
            .get("levels", {})
            .get(f"ADM{self.level.currentData()}", {})
        )
        self.availability.setText(
            str(v.get("id", "")) + " " + str(v.get("year", ""))
            if self.boundary() == "gb" and v
            else self.t(
                "Check source coverage. No automatic substitution.",
                "راجع التغطية. مفيش استبدال تلقائي.",
            )
        )
        self.set_entries([] if self.country.currentData() else self.outlines)

    def boundary(self):
        return ("gb", "ne", "hdx", "local")[self.provider.currentIndex()]

    def load_regions(self):
        iso = self.country.currentData() or "local"
        n = self.level.currentData()
        if n is None:
            return
        src = self.boundary()
        parent = self.parents[-1] if self.parents else None
        local = None
        if src == "local":
            path = QFileDialog.getOpenFileName(
                self, self.t("Polygon file", "ملف المضلعات")
            )[0]
            if not path:
                return
            text, ok = QInputDialog.getText(
                self,
                "ID, name",
                self.t("ID field, name field", "حقل الكود، حقل الاسم"),
                text="id,name",
            )
            if not ok or len(text.split(",")) != 2:
                return
            local = (path, *[s.strip() for s in text.split(",")])
        if src == "ne" and n == 0:
            self.received([r for r in self.outlines if r["iso"] == iso])
            return
        c = self.cache()
        from .globe_review import apply_review

        reviews = self.settings("parent_reviews", {})
        minimum = self.min_share.value() / 100
        self.submit(
            f"{iso} · {src} · ADM{n}",
            lambda check, p: [
                apply_review(r, parent, reviews)
                for r in regions(c, check, p, iso, n, src, parent, local)
                if r.get("relation") != "spatial"
                or r.get("share") is None
                or r["share"] >= minimum
            ],
            self.received,
        )

    def received(self, entries):
        self.set_entries(entries)
        self.map.fit()
        self.availability.setText(
            str(len(entries))
            + "  ·  "
            + (
                entries[0]["version"][:32]
                if entries
                else self.t("No matches", "مفيش نتائج")
            )
        )
        if any(r["candidate"] for r in entries):
            self.message(
                self.t(
                    "Spatial candidates only. Confirm before use.",
                    "ترشيح مكاني فقط. راجع العلاقة قبل الاعتماد.",
                )
            )

    def set_entries(self, entries):
        for r in entries:
            if key(r) not in self.catalog and len(self.catalog) >= max(
                500, self.memory_mb.value() * 50
            ):
                self.catalog.pop(next(iter(self.catalog)))
            self.catalog[key(r)] = r
        self.entries = entries
        self.store = {key(r): r for r in self.outlines + self.rows + entries}
        self.words = [[fold(a) for a in r["aliases"]] for r in entries]
        self.filter_rows()

    def filter_rows(self):
        self.indices = rank(self.filter.text(), self.words, len(self.words) < 2500)
        self.model.setStringList([self.title(self.entries[i]) for i in self.indices])
        self.sync()

    def title(self, r):
        label = {"accept": self.t("[local approval] ", "[اعتماد محلي] "),
                 "reject": self.t("[rejected] ", "[مرفوض] ")}
        return (
            label.get(r.get("parent_review", {}).get("status"), "")
            + ("⚠ " if r["invalid"] else "? " if r["candidate"] else "")
            + str((r.get("ar") if self.arabic else None) or r["name"])
            + "  ·  "
            + r["id"]
            + " · "
            + r["iso"]
            + " / "
            + r["level"]
            + " · "
            + r["provider"]
            + (" · " + str(r["parent"]) if r.get("parent") else "")
            + (f" · {r['share']:.2%}" if r.get("share") is not None else "")
        )

    def highlights(self):
        return [
            self.entries[self.indices[i.row()]]
            for i in self.regions.selectionModel().selectedRows()
            if i.row() < len(self.indices)
        ]

    def sync(self):
        if self.closed:
            return
        active = self.highlights()
        self.count.setText(
            self.t("Study area", "نطاق الدراسة")
            + f"   {len(self.rows)} · "
            + self.t("Highlighted", "محدد")
            + f" {len(active)}"
        )
        cap = self.preview.value()
        self.map.display(
            [self.entries[i] for i in self.indices[:cap]], (active + self.rows)[:cap]
        )

    def invert(self):
        self.regions.selectionModel().select(
            QItemSelection(
                self.model.index(0), self.model.index(len(self.indices) - 1)
            ),
            QItemSelectionModel.Toggle,
        )

    def ids(self):
        text, ok = QInputDialog.getMultiLineText(
            self, "IDs", self.t("One code per line", "كود في كل سطر")
        )
        if ok:
            ids = set(text.splitlines())
            selected = [r for r in self.entries if r["id"] in ids]
            if len(selected) != len(ids):
                self.message(self.t("Unknown IDs", "أكواد غير متاحة"))
                return
            self.highlight(selected)

    def highlight(self, rows):
        self.filter.clear()
        self.timer.stop()
        self.filter_rows()
        ids = {key(r) for r in rows}
        sel = QItemSelection()
        for pos, i in enumerate(self.indices):
            if key(self.entries[i]) in ids:
                sel.select(self.model.index(pos), self.model.index(pos))
        self.regions.selectionModel().select(sel, QItemSelectionModel.ClearAndSelect)

    def parent_filter(self):
        chosen = self.highlights()
        pos = self.level.currentIndex()
        if len(chosen) != 1 or pos < 0 or pos + 1 >= self.level.count():
            self.message(
                self.t(
                    "Choose one parent with a lower level",
                    "اختار منطقة واحدة ليها مستوى أدنى",
                )
            )
            return
        if chosen[0].get("parent_review", {}).get("status") == "reject":
            self.message(self.t("Rejected parent link", "علاقة مرفوضة"))
            return
        self.parents.append(chosen[0])
        self.level.setCurrentIndex(pos + 1)
        self.load_regions()

    def up(self):
        if self.parents:
            row = self.parents.pop()
            self.level.setCurrentIndex(self.level.findData(int(row["level"])))
            self.load_regions()

    def include(self):
        selected = self.highlights()
        if any(r.get("parent_review", {}).get("status") == "reject" for r in selected):
            self.message(self.t("Review rejected links first", "راجع العلاقات المرفوضة أولاً"))
            return
        if any(r["candidate"] for r in selected) and not self.confirm(
            self.t(
                "Accept uncertain spatial relationship?",
                "اعتماد العلاقة المكانية غير المؤكدة؟",
            )
        ):
            return
        existing = {key(r) for r in self.rows}
        self.set_rows(self.rows + [r for r in selected if key(r) not in existing])
        self.regions.clearSelection()

    def set_rows(self, rows, remember=True):
        if remember:
            self.history = self.history[: self.cursor + 1] + [rows]
            self.history = self.history[-30:]
            self.cursor = len(self.history) - 1
        self.rows = rows
        self.basket.clear()
        for r in rows:
            self.basket.addItem(r["iso"] + " / " + r["level"] + " · " + self.title(r))
        self.sync()

    def undo(self, amount):
        self.cursor = max(0, min(len(self.history) - 1, self.cursor + amount))
        self.set_rows(self.history[self.cursor], False)

    def remove(self):
        skip = {i.row() for i in self.basket.selectedIndexes()}
        self.set_rows([r for i, r in enumerate(self.rows) if i not in skip])

    def pick(self, g, extend=False):
        try:
            if g.isEmpty() or not g.isGeosValid():
                raise GeoError("Invalid geometry / شكل غير صالح")
            if self.custom.isChecked() and g.type() == 2:
                r = record(
                    g,
                    "local",
                    "custom",
                    "drawn",
                    hashlib.sha256(bytes(g.asWkb())).hexdigest(),
                    "shape",
                    self.t("Study area", "نطاق الدراسة"),
                )
                self.store[key(r)] = r
                self.set_rows(self.rows + [r])
                self.map.fit()
                return
            method = ("intersects", "within", "contains", "touches")[
                self.predicate.currentIndex()
            ]
            found = {key(r): r for r in self.highlights()} if extend else {}
            box = g.boundingBox()
            for r in self.entries:
                if not box.intersects(QgsRectangle(*r["_bounds"])):
                    continue
                shape = geom(r)
                if getattr(shape, method)(g):
                    if key(r) in found:
                        found.pop(key(r))
                    else:
                        found[key(r)] = r
            self.highlight(list(found.values()))
            if not found:
                self.message(self.t("No matches", "مفيش معالم مطابقة"))
        except Exception as exc:
            self.message(diagnostic(exc))

    def by_extent(self):
        b = self.map.canvas.extent()
        if self.map.canvas.mapSettings().destinationCrs() == crs(4326):
            if b.width() >= 360:
                b = b.intersect(QgsRectangle(-180, -90, 180, 90))
                if not b.isEmpty():
                    b = QgsRectangle(-180, b.yMinimum(), 180, b.yMaximum())
        self.map.pick(QgsGeometry.fromRect(b))

    def coordinates(self):
        value, ok = QInputDialog.getText(
            self,
            "EPSG:4326",
            self.t(
                "Longitude,latitude or west,south,east,north",
                "خط الطول،العرض أو غرب،جنوب،شرق،شمال",
            ),
        )
        if not ok:
            return
        try:
            nums = list(map(float, value.replace("،", ",").split(",")))
            if len(nums) == 2 and -180 <= nums[0] <= 180 and -90 <= nums[1] <= 90:
                g = QgsGeometry.fromPointXY(QgsPointXY(*nums))
            else:
                g = QgsGeometry.unaryUnion(boxes(nums))
            self.pick(g)
            self.map.reset()
            self.map.canvas.setCenter(g.centroid().asPoint())
            self.map.canvas.refresh()
        except Exception:
            self.message(self.t("Check coordinates", "راجع الإحداثيات"))

    def project(self):
        layers = {
            l.name() + " · " + l.id(): l
            for l in QgsProject.instance().mapLayers().values()
            if isinstance(l, QgsVectorLayer)
            and l.geometryType() == 2
            and l.crs().isValid()
        }
        if not layers:
            self.message(
                self.t("No polygon layers in project", "مفيش طبقات مضلعات في المشروع")
            )
            return
        k, ok = QInputDialog.getItem(
            self,
            "QGIS",
            self.t(
                "Use selected features, or whole layer if none",
                "استخدم المحدد أو كل الطبقة لو مفيش تحديد",
            ),
            list(layers),
            0,
            False,
        )
        if not ok:
            return
        layer = layers[k]
        if (
            layer.selectedFeatureCount() or layer.featureCount()
        ) > self.preview.value():
            self.message(
                self.t(
                    "Use Local polygons for large files",
                    "استخدم الحدود المحلية للملفات الكبيرة",
                )
            )
            return
        try:
            t = QgsCoordinateTransform(
                layer.crs(), crs(4326), QgsProject.instance().transformContext()
            )
            t.setAllowFallbackTransforms(False)
            shapes = []
            for f in (
                layer.getSelectedFeatures()
                if layer.selectedFeatureCount()
                else layer.getFeatures()
            ):
                g = f.geometry()
                if int(g.transform(t)) or g.isEmpty() or not g.isGeosValid():
                    raise GeoError("Invalid project geometry")
                shapes.append(g)
            self.pick(QgsGeometry.unaryUnion(shapes))
        except Exception as e:
            self.message(diagnostic(e))

    def cities(self):
        query = self.filter.text().strip()
        if not query:
            self.message(
                self.t("Enter a city in the name field", "اكتب المدينة في خانة الاسم")
            )
            return
        c = self.cache()
        iso = self.country.currentData()

        def find(check, p):
            result = []
            with archive(c, PLACES, check, p) as (layer, receipt):
                for f in layer.getFeatures():
                    check()
                    if iso and f["ADM0_A3"] != iso:
                        continue
                    v = fields(f)
                    if any(
                        fold(query) in fold(v[k]) for k in v if k.startswith("name")
                    ):
                        a = f.geometry().asPoint()
                        result.append(
                            (
                                v["name"]
                                + " · "
                                + v["adm0_a3"]
                                + " · "
                                + v.get("ne_id", str(f.id())),
                                a.x(),
                                a.y(),
                            )
                        )
                del layer
            return result

        def show(items):
            if not items:
                self.message(self.t("No matching city", "المدينة مش موجودة"))
                return
            names = [r[0] for r in items]
            name, ok = QInputDialog.getItem(
                self, "Natural Earth", query, names, 0, False
            )
            if ok:
                p = QgsPointXY(*items[names.index(name)][1:])
                self.map.canvas.setCenter(self.map.transform().transform(p))
                self.map.canvas.zoomScale(300000)
                self.pick(QgsGeometry.fromPointXY(p))

        self.submit("Natural Earth", find, self.deferred(show))

    def source_key(self):
        return SOURCES[self.source.currentIndex()]

    def find_years(self):
        from .geo_catalog import worldpop_years
        countries = {row["iso"] for row in self.rows}
        if len(countries) != 1:
            self.message(self.t("Select regions in one country", "حدد مناطق في دولة واحدة"))
            return
        iso = countries.pop()
        cache = self.cache()

        def show(result):
            if self.source_key() != "worldpop" or {row["iso"] for row in self.rows} != {iso}:
                return
            years = list(map(str, result["years"]))
            receipt = result["receipt"]
            status = self.t("Expired cache", "بيانات منتهية الصلاحية") if receipt["stale"] else receipt["cache"]
            title = f"WorldPop WPGP · {iso} · {status} · {receipt['retrieved']}"
            selected, ok = QInputDialog.getItem(self, "WorldPop", title, years,
                                                len(years)-1, False)
            if ok and selected in years:
                self.year.setValue(int(selected))

        self.submit("WorldPop", lambda check, progress: worldpop_years(cache, iso, check, progress),
                    self.deferred(show))

    def sources(self):
        src = self.source_key()
        p = PROVIDERS[
            {"coverage": "local", "local_osm": "osm", "reference": "ne"}.get(src, src)
        ]
        mode = (
            self.t("Cached files only", "ملفات محفوظة فقط")
            if self.offline.isChecked()
            else self.t("Availability checked on request", "التحقق عند الطلب")
        )
        self.details.setText(
            f"{mode}\n{p.name} · {p.coverage} · {p.types}\n{p.status} · {p.license}\n{p.attribution}\n{p.url}"
        )
        if src == "local_osm":
            self.details.setText(
                self.t(
                    "Local OSM extract · confirm source and edition",
                    "ملف OSM محلي · راجع المصدر والإصدار",
                )
                + "\nODbL 1.0\n"
                + OSM
            )
        elif src == "coverage":
            self.details.setText(
                self.t(
                    "Boundaries only · Review source credits at step 7",
                    "الحدود فقط · راجع حقوق المصادر في الخطوة ٧",
                )
            )
        self.local.setEnabled(src in ("local", "local_osm", "climate", "hydrosheds"))
        self.region.setEnabled(src in ("osm", "overpass", "hydro"))
        self.member.setEnabled(src == "hydro")
        self.fallback.setEnabled(src == "overpass")
        self.year.setEnabled(src == "worldpop")
        self.lookup_years.setVisible(src == "worldpop")
        old = self.chosen()
        self.categories.clear()
        allowed = (
            REFERENCE
            if src == "reference"
            else TAGS
            if src in ("osm", "local_osm", "overpass")
            else {}
        )
        for k in allowed:
            label = QListWidgetItem(self.t(k.title(), LABELS[k]))
            label.setData(Qt.UserRole, k)
            label.setToolTip(
                "Natural Earth · 1:10m" if src == "reference" else "=".join(TAGS[k])
            )
            label.setCheckState(Qt.Checked if k in old else Qt.Unchecked)
            self.categories.addItem(label)
        self.filter_types()

    def chosen(self):
        return [
            w.data(Qt.UserRole) for w in self.items() if w.checkState() == Qt.Checked
        ]

    def items(self):
        for i in range(self.categories.count()):
            yield self.categories.item(i)

    def filter_types(self):
        for w in self.items():
            w.setHidden(
                fold(self.cat_search.text())
                not in fold(w.text() + " " + w.data(Qt.UserRole))
            )

    def clear_categories(self):
        for w in self.items():
            w.setCheckState(Qt.Unchecked)

    def star_category(self):
        w = self.categories.currentItem()
        if w:
            self.favorite("categories", w.data(Qt.UserRole))

    def star_region(self):
        for r in self.highlights():
            self.favorite("regions", list(key(r)))
        starred = self.settings("regions", [])
        self.highlight([r for r in self.entries if list(key(r)) in starred])

    def apply_group(self):
        i = self.group.currentIndex()
        selected = (
            GROUPS[i][2].split()
            if i < len(GROUPS)
            else (GROUPS[0][2] + " " + GROUPS[1][2]).split()
            if i == len(GROUPS)
            else self.settings("categories", [])
        )
        for w in self.items():
            w.setCheckState(
                Qt.Checked if w.data(Qt.UserRole) in selected else Qt.Unchecked
            )

    def select_crs(self):
        refs = list(
            dict.fromkeys(
                self.settings("references", []) + self.settings("recent_crs", [])
            )
        )
        if not refs:
            self.message(
                self.t(
                    "Star a CRS or prepare a dataset first",
                    "احفظ نظام أو جهز بيانات الأول",
                )
            )
            return
        name, ok = QInputDialog.getItem(
            self,
            "CRS",
            self.t("Favorites and recent", "المفضلة والأخيرة"),
            refs,
            0,
            False,
        )
        if ok and name.startswith("EPSG:"):
            self.crs.setCrs(crs(int(name[5:])))

    def original_crs(self):
        if self.source_key() != "local":
            if self.source_key() in (
                "coverage",
                "reference",
                "places",
                "osm",
                "overpass",
                "local_osm",
            ):
                self.crs.setCrs(crs(4326))
            else:
                self.message(
                    self.t(
                        "Check raster metadata for native grid",
                        "راجع بيانات الشبكة الأصلية",
                    )
                )
            return
        path = Path(self.local.text())

        def probe(check, p):
            from .geo_import import vector

            if not path.is_file():
                raise GeoError("Select a local vector file first")
            ref = vector(path, {}, check).crs().authid()
            if not ref.startswith("EPSG:"):
                raise GeoError("Missing native EPSG")
            return int(ref[5:])

        self.submit("EPSG", probe, lambda code: self.crs.setCrs(crs(code)))

    def project_crs(self):
        self.crs.setCrs(QgsProject.instance().crs())

    def recommend(self):
        if not self.rows:
            return
        try:
            purpose = ("distance", "area", "display", "area")[
                self.operation.currentIndex()
            ]
            rec = recommend(envelope(self.rows), purpose)
            if rec == "geodesic":
                self.crs.setCrs(crs(4326))
                self.message(
                    self.t(
                        "Use geodesic distance. No single suitable zone.",
                        "استخدم المسافة الجيوديسية. مفيش نطاق واحد مناسب.",
                    )
                )
            else:
                self.crs.setCrs(crs(int(rec.split(":")[1])))
        except Exception as e:
            self.message(diagnostic(e))

    def crs_changed(self):
        ref = self.crs.crs()
        if not ref.isValid():
            self.crsinfo.setText("—")
            return
        info = [
            ref.description(),
            ref.authid(),
            QgsUnitTypes.toString(ref.mapUnits()),
            ref.bounds().toString(3),
        ]
        if ref.isGeographic():
            info.append(
                self.t(
                    "Angular units · avoid planar areas",
                    "وحدات زاوية · تجنب المساحات المستوية",
                )
            )
        if hasattr(ref, "verticalCrs") and ref.verticalCrs().isValid():
            info.append(
                self.t(
                    "Vertical component · no height conversion",
                    "مكون رأسي · لا يوجد تحويل ارتفاع",
                )
            )
        for op in QgsDatumTransform.operations(crs(4326), ref):
            info.append(
                str(op.name)
                + " · "
                + (str(op.accuracy) + " m" if op.accuracy >= 0 else "?")
            )
            info.extend(
                g.shortName + (" ✓" if g.isAvailable else " ×") for g in op.grids
            )
        self.crsinfo.setText("\n".join(info))

    def set_profile(self):
        i = self.profile.currentIndex()
        mb, n = PROFILES[PROFILE[i]]
        for w, v in [(self.memory_mb, mb), (self.chunk, n)]:
            w.setValue(v)
            w.setEnabled(i == 3)

    def defaults(self):
        self.profile.setCurrentIndex(0)
        self.set_profile()
        for k, v in dict(max_mb=1024, days=30, max_stale_days=0, download_mb=256, preview=500).items():
            getattr(self, k).setValue(v)

    def browse(self):
        name = QFileDialog.getOpenFileName(
            self, self.t("Local data", "البيانات المحلية")
        )[0]
        if name:
            self.local.setText(name)

    def prefer(self):
        src = self.source_key()
        self.put(
            "priority", [src] + [s for s in self.settings("priority", []) if s != src]
        )
        self.status_panel()

    def selection_digest(self):
        from hashlib import sha256
        return sha256(json.dumps(sorted(key(r) for r in self.rows), default=str).encode()).hexdigest()

    def status_panel(self):
        order = self.settings("priority", [])
        keys = list(dict.fromkeys([k for k in order if k in SOURCES] + list(SOURCES)))
        states = self.settings("states", {})
        text = [self.t("Current selection · last attempts", "المناطق المحددة · آخر المحاولات")]
        for i, k in enumerate(keys):
            last = states.get(k, {}).get(self.selection_digest(), {})
            text.append(
                f"{i + 1}. {self.source.itemText(SOURCES.index(k))} · "
                + str(last or self.t("Unknown", "غير معروف"))
            )
        choice, ok = QInputDialog.getItem(
            self,
            self.t("Previous preparation attempts", "محاولات التجهيز السابقة"),
            "\n".join(text),
            [self.source.itemText(SOURCES.index(k)) for k in keys],
            0,
            False,
        )
        if ok:
            self.source.setCurrentText(choice)

    def failed_groups(self):
        try:
            root = Path(self.output.text())
            if not root.is_absolute():
                raise GeoError("Choose the previous folder")
            path = root / "run/groups.json"
            if path.stat().st_size > 16777216:
                raise GeoError("Large manifest")
            receipt = json.loads(path.read_bytes())
            if (
                receipt["source"] != self.source_key()
                or receipt["partition"] != self.partition.currentIndex()
            ):
                raise GeoError(
                    self.t(
                        "Restore the provider and grouping first",
                        "ارجع للمصدر والتقسيم الأصلي الأول",
                    )
                )
            failures = receipt["failed"]
            if not failures:
                raise GeoError("No failed groups")
            all_label = self.t("All", "الكل")
            choice, ok = QInputDialog.getItem(
                self,
                "Retry",
                self.t(
                    "Current settings · fresh output", "الإعدادات الحالية · مجلد جديد"
                ),
                [all_label] + [str(f["group"]) for f in failures],
                0,
                False,
            )
            if not ok:
                return
            wanted = {
                tuple(r)
                for f in failures
                if choice in (all_label, f["group"])
                for r in f["regions"]
            }
            selected = [r for r in self.rows if key(r) in wanted]
            if not wanted or len(selected) != len(wanted):
                raise GeoError("Restore original selection and editions")
            if receipt["partition"] == 4:
                requested = {
                    f["group"].removeprefix("category-")
                    for f in failures
                    if choice in (all_label, f["group"])
                }
                if not requested or not requested.issubset(self.chosen()):
                    raise GeoError("Restore original categories")
                for item in self.items():
                    item.setCheckState(
                        Qt.Checked
                        if item.data(Qt.UserRole) in requested
                        else Qt.Unchecked
                    )
            self.set_rows(selected)
            self.last = None
            self.retry()
        except (ValueError, KeyError, TypeError, OSError) as exc:
            self.message(diagnostic(exc))

    def destination(self):
        folder = QFileDialog.getExistingDirectory(
            self,
            self.t("Output parent", "مجلد النتائج"),
            self.recent_outputs[0] if self.recent_outputs else "",
        )
        if folder:
            self.recent_outputs = list(dict.fromkeys([folder] + self.recent_outputs))[
                : self.limit_history.value()
            ]
            self.output.setText(str(Path(folder) / "Atlas"))

    def options(self):
        auth = self.crs.crs().authid()
        if not auth.startswith("EPSG:"):
            raise GeoError("Choose an EPSG CRS")
        d = {
            k: getattr(self, k).value()
            for k in (
                "chunk",
                "memory_mb",
                "max_mb",
                "days",
                "download_mb",
                "preview",
                "year",
            )
        }
        d.update(
            {
                k: getattr(self, k).isChecked()
                for k in ("offline", "dissolve", "duplicates", "atlas")
            }
        )
        d.update(
            source=self.source_key(),
            categories=self.chosen(),
            profile=PROFILE[self.profile.currentIndex()],
            operation=self.operation.currentIndex(),
            epsg=int(auth.split(":")[1]),
            geometry=self.geometry.currentIndex(),
            fallback=("none", "cache", "osm", "cache_osm")[self.fallback.currentIndex()],
        )
        return d

    def summary(self):
        rows = self.rows
        t = self.t
        lines = [
            f"{len({r['iso'] for r in rows})}  /  {len(rows)}   ·   {self.profile.currentText()}   ·   "
            + t("Offline", "بدون إنترنت")
            if self.offline.isChecked()
            else f"{len(rows)} · {self.profile.currentText()} · " + t("Online", "متصل")
        ]
        if self.partition.currentIndex():
            from .globe_rules import partitions

            lines.append(
                t(
                    "Independent groups · do not sum overlaps",
                    "مجموعات مستقلة · متجمعش التداخلات",
                )
            )
            lines.extend(
                list(partitions(rows, self.partition.currentIndex(), self.chosen()))[
                    :250
                ]
            )
        for r in rows[:250]:
            lines.append(
                f"{r['iso']} · {r['level']} · {self.title(r)} · {r['provider']} · {r['version'][:26]}"
            )
        if rows:
            lines.append(str([round(v, 5) for v in envelope(rows)]))
        for src in sorted({r["provider"] for r in rows}):
            pr = PROVIDERS.get(src, PROVIDERS["local"])
            lines.append(pr.attribution + " · " + pr.license)
        lines.extend(
            [
                self.source.currentText(),
                " · ".join(self.chosen()),
                self.details.text(),
                self.crs.crs().authid(),
                self.output.text(),
                t(
                    "Size unknown until retrieval. Check licences, overlaps and coverage.",
                    "الحجم غير معروف قبل التنزيل. راجع الرخص والتداخل والتغطية.",
                ),
            ]
        )
        if any(r["invalid"] for r in rows):
            lines.insert(0, t("Invalid geometry", "هندسة غير صالحة"))
        if len(rows) > 250:
            lines.insert(0, t("Showing first 250 rows", "أول ٢٥٠ صف فقط"))
        return "\n".join(lines)

    def page(self, i):
        self.stack.setCurrentIndex(i)
        self.prev.setEnabled(i > 0)
        self.next.setEnabled(i < len(STEPS) - 1)
        if i in (4, 6):
            self.review.setPlainText(self.summary())
            self.audit.setPlainText(self.summary())

    def audit_regions(self):
        rows = self.rows.copy()
        dissolve = self.dissolve.isChecked()

        def inspect(check, p):
            layer, union = coverage(rows, dissolve, check)
            return union.isGeosValid()

        self.submit(
            self.t("Validate", "تحقق"),
            inspect,
            lambda _: self.audit.appendPlainText(
                self.t("Valid coverage", "الحدود صالحة")
            ),
        )

    def checked_links(self, rows):
        from .globe_review import current_links

        parents = {**self.catalog, **self.store}
        parents.update((key(r), r) for r in self.parents)
        return current_links(rows, self.settings("parent_reviews", {}), parents)

    def active_input(self):
        return self.local.text() if self.source_key() in (
            "local", "local_osm", "climate", "hydrosheds"
        ) else ""

    def execute(self, resume=False):
        try:
            root = Path(self.output.text())
            if (
                not self.rows
                or not root.is_absolute()
                or (root.exists() and not resume)
                or not root.parent.is_dir()
            ):
                raise GeoError(
                    self.t(
                        "Add regions and choose a new absolute output folder",
                        "أضف مناطق واختار مجلد ناتج جديد",
                    )
                )
            o = self.options()
            target = self.crs.crs()
            if getattr(target, "isVertical", lambda: False)() or (
                hasattr(target, "verticalCrs") and target.verticalCrs().isValid()
            ):
                raise GeoError(
                    self.t("Choose a horizontal CRS only", "اختار نظام أفقي فقط")
                )
            o.update(
                {
                    k: getattr(self, k).text()
                    for k in (
                        "region",
                        "member",
                        "units",
                        "period",
                        "variable",
                        "field",
                        "value",
                    )
                }
            )
            o.update(
                input=self.active_input(),
                accept=self.terms.isChecked(),
                partition=self.partition.currentIndex(),
                conditions=self.conditions,
            )
            if o["partition"] == 4 and o["source"] not in ("reference", "local_osm"):
                raise GeoError(
                    self.t(
                        "Group categories only for Natural Earth or local OSM",
                        "تقسيم الفئات متاح للبيانات المرجعية أو ملف OSM محلي",
                    )
                )
            if (o["conditions"] or o.get("field")) and o["source"] in (
                "coverage",
                "dem",
                "cover",
                "worldpop",
                "climate",
                "hydrosheds",
            ):
                raise GeoError(
                    self.t(
                        "Clear feature filters for this source",
                        "امسح شروط المعالم للمصدر ده",
                    )
                )
            self.current_source = o["source"]
            self.current_scope = self.selection_digest()
            if (
                o["source"] in ("osm", "overpass", "reference", "local_osm")
                and not o["categories"]
            ):
                raise GeoError(
                    self.t("Select categories in step 3", "اختار الفئات في الخطوة ٣")
                )
            if o["atlas"] and (
                self.crs.crs().isGeographic()
                or self.crs.crs().mapUnits() != crs(3857).mapUnits()
            ):
                raise GeoError(
                    self.t("Select a metre projection", "اختار إسقاط بالمتر")
                )
            c = self.cache()
            rows = self.checked_links(self.rows)
            self.review.setPlainText(self.summary())
            code = self.crs.crs().authid()
            self.put(
                "recent_crs",
                list(dict.fromkeys([code] + self.settings("recent_crs", [])))[:10],
            )
            self.lastout = root
            self.put("session", self.snapshot())
            self.submit(
                self.source.currentText()
                + " · "
                + rows[0]["name"]
                + " · "
                + str(len(rows)),
                lambda check, p: execute_groups(c, check, p, rows, o, root, resume=resume),
                self.results,
                True,
            )
        except Exception as e:
            self.message(diagnostic(e))

    def results(self, parts):
        self.map.detach()
        self.map.extra = []
        remaining = self.preview.value()
        for part in parts:
            name = part["name"]
            if part.get("group"):
                self.review.appendPlainText(part["group"])
            if name == "raster":
                self.review.appendPlainText(
                    name + " · " + str(part["quality"]["width"])
                )
                continue
            self.review.appendPlainText(
                f"{name}  ·  {part['count']}   ⚠ {part['invalid'] + part['excluded']}"
            )
            if not part["count"]:
                self.review.appendPlainText(
                    self.t(
                        "No matching features. Coverage may be incomplete.",
                        "مفيش معالم مطابقة. التغطية ممكن تكون ناقصة.",
                    )
                )
            path = str(self.lastout / part.get("group", "") / name / "data.gpkg")
            if self.load.isChecked():
                QgsProject.instance().addMapLayer(QgsVectorLayer(path, name, "ogr"))
            if (
                name != "coverage"
                and 0 < part["count"] <= remaining
                and len(self.map.extra) < 32
            ):
                remaining -= part["count"]
                self.map.extra.append(QgsVectorLayer(path, name, "ogr"))
        self.sync()
        self.map.fit()
        self.message(
            self.t(
                "Prepared. Check missing or excluded features.",
                "تم التجهيز. راجع المعالم الناقصة أو المستبعدة.",
            )
        )

    def confirm(self, text):
        return (
            QMessageBox.question(
                self,
                self.windowTitle(),
                text,
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            == QMessageBox.Yes
        )

    def export(self):
        path = QFileDialog.getSaveFileName(self, "Diagnostics", "status.json")[0]
        if path:
            try:
                with open(path, "x", encoding="utf8") as out:
                    json.dump(
                        [
                            {k: v for k, v in r.items() if k != "error"}
                            for r in self.log
                        ],
                        out,
                    )
            except OSError as exc:
                self.message(diagnostic(exc))

    def cache_manager(self):
        c = self.cache()
        self.submit(
            self.t("Verify cache", "تحقق من التخزين"),
            lambda check, p: inspect_cache(c, check),
            self.deferred(self.cache_list),
        )

    def cache_list(self, items):
        t = self.t
        dialog = QDialog(self)
        dialog.resize(670, 400)
        box = QVBoxLayout(dialog)
        box.addWidget(
            QLabel(f"{self.root} · {shutil.disk_usage(self.root).free // 1048576} MiB")
        )
        w = QListWidget()
        box.addWidget(w)
        for item in items:
            mark = (
                "!"
                if item.get("corrupt")
                else "⌛"
                if item.get("stale")
                else "…"
                if item.get("partial")
                else "✓"
            )
            w.addItem(
                mark
                + str(item.get("collection", ""))
                + " "
                + str(item.get("dataset", item.get("host", "")))
                + " · "
                + str(item.get("version") or item["key"][:12])
                + f" · {item.get('bytes', 0):,} B · "
                + item.get("retrieved", "")
            )
            w.item(w.count() - 1).setToolTip(str(item))
        msg = QLabel(
            t(
                "To refresh select Refresh then repeat the original request. Eligible partial files resume automatically.",
                "للتحديث فعّل التحديث وأعد الطلب. التحميل المؤهل بيستكمل تلقائي.",
            )
        )
        msg.setWordWrap(True)
        box.addWidget(msg)

        def remove(expired):
            keys = [
                v["key"]
                for i, v in enumerate(items)
                if not v.get("partial")
                and not v.get("collection")
                and (v.get("stale") if expired else i == w.currentRow())
            ]
            if keys and self.confirm(t("Remove cached copies?", "مسح النسخ المحفوظة؟")):
                dialog.accept()
                c = self.cache()

                def work(check, p):
                    for k in keys:
                        c.manage(check, k)
                    return inspect_cache(c, check)

                self.submit(t("Remove", "مسح"), work, self.deferred(self.cache_list))

        def pin():
            if w.currentRow() < 0:
                return
            item = items[w.currentRow()]
            name, ok = QInputDialog.getMultiLineText(
                dialog,
                t("Offline collection", "مجموعة بدون إنترنت"),
                t("One name per line, blank to unpin", "اسم لكل سطر أو اتركه فارغ لإلغاء التثبيت"),
                "\n".join(item.get("collections", [])),
            )
            if ok:
                dialog.accept()
                c = self.cache()

                def work(check, p):
                    c.pin_many(item["key"], [n.strip() for n in name.splitlines() if n.strip()], check)
                    return inspect_cache(c, check)

                self.submit("Pin", work, self.deferred(self.cache_list))

        def export_group():
            names = sorted({n for item in items for n in item.get("collections", [])})
            if not names:
                msg.setText(t("Pin a dataset first", "ثبّت البيانات أولاً"))
                return
            title = t("Export offline collection", "تصدير مجموعة بدون إنترنت")
            name, ok = QInputDialog.getItem(dialog, title, title, names, 0, False)
            if not ok:
                return
            dest = QFileDialog.getSaveFileName(dialog, t("New folder name", "اسم مجلد جديد"))[0]
            if dest:
                dialog.accept()
                cache = self.cache()
                self.submit(title, lambda check, p: cache.export_group(name, dest, check),
                            lambda n: self.message(title + " · " + str(n)))

        for label, action in [
            (t("Export offline collection", "تصدير مجموعة بدون إنترنت"), export_group),
            (t("Pin / unpin", "تثبيت / إلغاء"), pin),
            (t("Remove selected", "احذف المحدد"), lambda: remove(False)),
            (t("Clear expired", "احذف المنتهي"), lambda: remove(True)),
            (t("Close", "إغلاق"), dialog.accept),
        ]:
            box.addWidget(button(label, action))
        dialog.exec_()
        if not sip.isdeleted(dialog):
            dialog.deleteLater()

    def snapshot(self):
        return decode(
            json.dumps(
                dict(
                    schema="atlas/1",
                    regions=[key(r) for r in self.rows],
                    settings={
                        **self.options(),
                        "partition": self.partition.currentIndex(),
                        "conditions": self.conditions,
                    },
                )
            )
        )

    def profile_session(self, saving):
        from .globe_session import FIELDS, save_session, restore_session

        if saving:
            title = self.t("Save paths and local polygons in this profile?",
                           "حفظ المسارات والحدود المحلية في البروفايل؟")
            if not self.confirm(title):
                return
            fields = {k: getattr(self, k).text() for k in FIELDS}
            preset = self.snapshot()
            rows = self.checked_links(self.rows)
            path = self.active_input()
            self.submit(title, lambda check, p: save_session(preset, rows, fields, path, check),
                        lambda doc: self.put("private_session", doc))
            return
        doc = self.settings("private_session", {})
        if not doc:
            raise GeoError("No saved profile session")
        path = doc["path"]
        title = self.t("Restore profile session", "استعادة جلسة البروفايل")
        if path and (not Path(path).is_file() or self.confirm(
                self.t("Relink local input?", "اختيار مسار جديد للملف المحلي؟"))):
            path = QFileDialog.getOpenFileName(self, title)[0]
            if not path:
                return

        def finish():
            self.local.setText(path)
            for k in FIELDS:
                getattr(self, k).setText(doc["fields"][k])

        def loaded(found):
            checked = self.checked_links(found.values())
            self.store.update((key(r), r) for r in checked)
            self.reopen(doc["preset"], finish)

        self.submit(title, lambda check, p: restore_session(doc, path, check),
                    self.deferred(loaded))

    def reopen(self, doc, after=None):
        preset = decode(json.dumps(doc))
        missing = {
            tuple(ref[:3]) for ref in preset["regions"] if tuple(ref) not in self.store
        }
        if not missing:
            self.apply(preset)
            return after() if after else None
        if any(provider == "local" for provider, _, _ in missing):
            raise GeoError(
                self.t(
                    "Reload the original local polygons first",
                    "حمّل الحدود المحلية الأصلية الأول",
                )
            )
        if not self.offline.isChecked() and not self.confirm(
            self.t("Retrieve missing boundary layers?", "تنزيل طبقات الحدود الناقصة؟")
        ):
            return
        c = self.cache()
        wanted = set(map(tuple, preset["regions"]))

        def load(check, p):
            found = {}
            for provider, iso, level in sorted(missing):
                if provider == "ne" and level == "0":
                    records = contacts(c, check, p)[1]
                else:
                    records = regions(c, check, p, iso, int(level), provider)
                found.update((key(r), r) for r in records if key(r) in wanted)
            return found

        def done(found):
            self.store.update(found)
            self.apply(preset)
            if after:
                after()

        self.submit(self.t("Revalidate selection", "مراجعة الاختيار"), load, done)

    def apply(self, doc):
        settings = decode(json.dumps(doc))
        wanted = set(map(tuple, settings["regions"]))
        rows = restore(settings, self.checked_links(
            r for k, r in self.store.items() if k in wanted
        ))
        o = settings["settings"]
        self.conditions = o.get("conditions", [])
        self.partition.setCurrentIndex(o.get("partition", 0))
        self.profile.setCurrentIndex(PROFILE.index(o["profile"]))
        for field in (
            self.local,
            self.region,
            self.field,
            self.value,
            self.member,
            self.period,
            self.variable,
            self.units,
            self.output,
        ):
            field.clear()
        self.refresh.setChecked(False)
        self.terms.setChecked(False)
        self.load.setChecked(False)
        self.source.setCurrentIndex(SOURCES.index(o["source"]))
        for k in (
            "chunk",
            "memory_mb",
            "max_mb",
            "days",
            "download_mb",
            "preview",
            "year",
        ):
            getattr(self, k).setValue(o[k])
        if o["offline"]:
            self.offline.setChecked(True)
        for k in ("dissolve", "duplicates", "atlas"):
            getattr(self, k).setChecked(o[k])
        self.geometry.setCurrentIndex(o["geometry"])
        self.operation.setCurrentIndex(o["operation"])
        self.fallback.setCurrentIndex(("none", "cache", "osm", "cache_osm").index(o["fallback"]))
        self.crs.setCrs(crs(o["epsg"]))
        for w in self.items():
            w.setCheckState(
                Qt.Checked if w.data(Qt.UserRole) in o["categories"] else Qt.Unchecked
            )
        self.set_rows(rows)
        self.map.fit()

    def presets(self):
        t = self.t
        choices = [
            t("Save as", "حفظ باسم"),
            t("Restore", "استعادة"),
            t("Update", "تحديث"),
            t("Rename", "تغيير الاسم"),
            t("Duplicate", "نسخة"),
            t("Delete", "حذف"),
            t("Import", "استيراد"),
            t("Export", "تصدير"),
            t("Clear history", "مسح السجل"),
            t("Reset", "إعادة ضبط"),
            t("Last session", "آخر جلسة"),
            t("Save profile session", "حفظ جلسة البروفايل"),
            t("Restore profile session", "استعادة جلسة البروفايل"),
        ]
        cmd, ok = QInputDialog.getItem(
            self, self.windowTitle(), t("Presets", "القوالب"), choices, 0, False
        )
        if not ok:
            return
        i = choices.index(cmd)
        all_items = self.settings("presets", {})
        try:
            if i in (11, 12):
                return self.profile_session(i == 11)
            if i == 10:
                return self.reopen(self.settings("session", {}))
            if i == 8:
                self.queries = []
                self.search.setCompleter(None)
                self.put("states", {})
                self.put("private_session", {})
                self.put("session", {})
                self.recent_outputs = []
                self.put("recent", [])
                self.put("recent_crs", [])
                self.search.clear()
                self.filter.clear()
                return
            if i == 9:
                self.cancel()
                self.set_rows([])
                self.conditions = []
                self.partition.setCurrentIndex(0)
                self.map.detach()
                self.map.extra = []
                self.offline.setChecked(True)
                self.defaults()
                self.nav.setCurrentIndex(0)
                self.country.setCurrentIndex(0)
                self.map.reset()
                return
            if i in (0, 3, 4):
                name, ok = QInputDialog.getText(
                    self, cmd, t("New name", "الاسم الجديد")
                )
                if not ok or not name.strip():
                    return
                if name in all_items:
                    raise GeoError("Name exists")
            if i in (1, 2, 3, 4, 5):
                old, ok = QInputDialog.getItem(
                    self, cmd, t("Selection", "الاختيار"), list(all_items), 0, False
                )
                if not ok or not old:
                    return
            if i == 0:
                all_items[name] = self.snapshot()
            if i == 1:
                self.reopen(all_items[old])
            if i == 2 and self.confirm(cmd + " " + old):
                all_items[old] = self.snapshot()
            if i in (3, 4):
                all_items[name] = all_items.pop(old) if i == 3 else all_items[old]
            if i == 5 and self.confirm(cmd + " " + old):
                del all_items[old]
            if i == 6:
                path = QFileDialog.getOpenFileName(self, cmd, "", "*.json")[0]
                if path:
                    with open(path, "rb") as f:
                        self.reopen(decode(f.read(4194305)))
            if i == 7:
                path = QFileDialog.getSaveFileName(self, cmd, "selection.json")[0]
                if path:
                    doc = self.snapshot()
                    with open(path, "x", encoding="utf8") as f:
                        json.dump(doc, f, ensure_ascii=False)
            self.put("presets", all_items)
        except Exception as e:
            self.message(
                self.t(
                    "Check preset and reload matching editions. ",
                    "راجع القالب وحمّل نفس إصدارات الحدود. ",
                )
                + diagnostic(e)
            )

    def help(self):
        QMessageBox.information(
            self,
            self.nav.currentText(),
            self.t(
                [
                    "Disable Offline to fetch catalogs. Click Load, select rows and Add. Ctrl-click the map to add. Right-click to finish polygons.",
                    "Choose a provider and review the terms. Use local files on outages.",
                    "Choose compatible feature types. Zero records does not establish absence.",
                    "Select a projected metre CRS for atlases.",
                    "Check geometry before processing.",
                    "Caches are shared. Low memory uses disk-backed identity checks.",
                    "Choose a new folder. Check complete/summary.json before using results.",
                ],
                [
                    "ألغِ بدون إنترنت لتحميل الفهرس. اختار المناطق واضغط إضافة. كليك يمين لإنهاء المضلع.",
                    "اختار المصدر وراجع الرخصة. استخدم ملف محلي عند الانقطاع.",
                    "حدد المعالم. الصفر لا يثبت عدم وجود الخدمة.",
                    "اختار إسقاط بالمتر للأطلس.",
                    "راجع سلامة الحدود.",
                    "وضع الذاكرة القليلة بيستخدم القرص.",
                    "اختار مجلد جديد وراجع complete/summary.json.",
                ],
            )[self.nav.currentIndex()],
        )
