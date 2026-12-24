"""Modeless workflow editor. Only queued signals cross the task/UI boundary."""

import json

from qgis.core import (
    QgsApplication,
    QgsProcessingAlgRunnerTask,
    QgsProcessingContext,
    QgsProcessingFeedback,
)
from qgis.PyQt.QtCore import Qt, pyqtSignal, QTimer
from qgis.PyQt.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QScrollArea,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
    QTabWidget,
    QMessageBox,
)

from .automation import Host, crs_check
from .workflow import load_workflow, parse_workflow, save_workflow


class TaskFeedback(QgsProcessingFeedback):
    detail = pyqtSignal(str)
    events = pyqtSignal(object)
    outcome = None
    last_text = ""

    def setProgressText(self, text):
        self.last_text = text
        self.detail.emit(text)


class WorkflowDialog(QDialog):
    task = None

    def __init__(self, parent):
        super().__init__(parent)
        # Poll the runner from the GUI thread. A destroyed-signal callback
        # would execute Python during native task teardown.
        self.disposed = False
        self._runner = self._release = None
        self._reaper = QTimer(self)
        self._reaper.setInterval(50)
        self._reaper.timeout.connect(self.runner_disposed)
        self.resize(1000, 760)
        self.options = dict(registry=Host(None, None).registry(), crs_check=crs_check)
        self.files = []
        self.folder = self.output = self.path = ""
        self.buttons = []
        layout = QVBoxLayout(self)
        self.language = QComboBox()
        self.language.addItems(["English", "العربية"])
        layout.addWidget(self.language)
        self.settings = QWidget()
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QScrollArea.NoFrame)
        self.scroll.setWidget(self.settings)
        layout.addWidget(self.scroll, 1)
        form = QVBoxLayout(self.settings)
        self.full = QPushButton()
        self.full.clicked.connect(self.full_workflow)
        form.addWidget(self.full)
        for group in (
            [
                ("Review changes", "مراجعة التعديلات", self.review_changes),
                ("Open JSON", "فتح ملف", self.open_file),
                ("Save as", "حفظ باسم", self.save),
            ],
            [
                ("Files", "ملفات", self.choose_files),
                ("Folder", "مجلد", self.choose_folder),
                ("Clear batch", "مسح الاختيار", self.clear),
                ("Output folder", "مجلد النتائج", self.choose_output),
            ],
        ):
            row = QHBoxLayout()
            form.addLayout(row)
            for en, ar, callback in group:
                button = QPushButton()
                button.clicked.connect(callback)
                row.addWidget(button)
                self.buttons.append((button, en, ar))
        self.selection = QLabel()
        self.selection.setTextFormat(Qt.PlainText)
        self.selection.setWordWrap(True)
        form.addWidget(self.selection)
        self.editor = QPlainTextEdit()
        self.editor.setLayoutDirection(Qt.LeftToRight)
        from .builder import Builder

        self.tabs = QTabWidget()
        self.builder = Builder(self)
        self.tabs.addTab(self.builder, "Builder")
        self.tabs.addTab(self.editor, "JSON")
        self.editor.textChanged.connect(self.edited)
        form.addWidget(self.tabs, 1)
        self.keep = QCheckBox()
        self.keep.setChecked(True)
        form.addWidget(self.keep)
        recovery_button = QPushButton("Review checkpoint / مراجعة نقطة الاستعادة")
        recovery_button.clicked.connect(self.checkpoint)
        form.addWidget(recovery_button)
        self.recovery = QComboBox()
        self.recovery.addItems(
            [
                "No checkpoints / بدون حفظ",
                "New checkpoint / حفظ جديد",
                "Resume or retry / استكمال أو إعادة المحاولة",
            ]
        )
        form.addWidget(self.recovery)
        self.discovery = QCheckBox(
            "Remember local paths for recovery / حفظ مسارات الاستعادة"
        )
        form.addWidget(self.discovery)
        self.discovery.toggled.connect(self.privacy_changed)
        self.restore = QPushButton("Restore last session / استعادة آخر جلسة")
        self.restore.clicked.connect(self.restore_session)
        form.addWidget(self.restore)
        self.run = QPushButton()
        self.run.clicked.connect(self.start)
        form.addWidget(self.run)
        self.bar = QProgressBar()
        self.status = QLabel()
        self.status.setTextFormat(Qt.PlainText)
        self.status.setWordWrap(True)
        self.cancel = QPushButton()
        self.cancel.setEnabled(False)
        self.cancel.clicked.connect(self.stop)
        for widget in (self.bar, self.status, self.cancel):
            layout.addWidget(widget)
        from .monitor import Monitor

        self.monitor = Monitor(self)
        self.monitor_button = QPushButton()
        self.monitor_button.clicked.connect(self.monitor.show)
        layout.addWidget(self.monitor_button)
        self.language.currentIndexChanged.connect(self.translate)
        self.translate()
        self.discover()

    def privacy_changed(self,checked):
        if not checked:
            self.remember_session(True)

    def discover(self):
        from qgis.PyQt.QtCore import QSettings
        from pathlib import Path
        from .home import KEY

        try:
            item = json.loads(QSettings().value(KEY + "unfinished", "null"))
            if (
                isinstance(item, list)
                and len(item) == 4
                and isinstance(item[1], str)
                and (Path(item[1]) / "survey-checkpoint.json").is_file()
            ):
                self.session = item
                self.discovery.setChecked(True)
                self.restore.setEnabled(True)
                self.status.setText(
                    self.t(
                        "Checkpoint found. Review before resuming",
                        "في نقطة استعادة. راجعها قبل التشغيل",
                    )
                )
                return
        except (OSError, ValueError, TypeError):
            pass
        self.restore.setEnabled(False)

    def restore_session(self):
        if self.task or not self.may_replace():
            return
        try:
            path, out, files, folder = self.session
            document = load_workflow(path, **self.options)
        except (OSError, ValueError, TypeError):
            self.status.setText(
                self.t("Reopen the original workflow", "افتح الملف الأصلي")
            )
            return
        self.editor.setPlainText(json.dumps(document, ensure_ascii=False, indent=2))
        self.path, self.output, self.files, self.folder = path, out, files, folder
        self.recovery.setCurrentIndex(2)
        self.refresh()
        self.builder.fit()

    def remember_session(self, finished=False):
        from qgis.PyQt.QtCore import QSettings
        from .home import KEY

        settings = QSettings()
        key = KEY + "unfinished"
        if finished or not self.discovery.isChecked():
            settings.remove(key)
            self.restore.setEnabled(False)
        elif self.feedback.recovery:
            settings.setValue(
                key, json.dumps([self.path, self.output, self.files, self.folder])
            )
            settings.sync()

    def t(self, en, ar):
        return ar if self.language.currentIndex() else en

    def edited(self):
        self.builder.states.clear()
        self.builder.redraw()

    def may_replace(self):
        if not self.editor.document().isModified():
            return True
        return (
            QMessageBox.question(
                self,
                self.windowTitle(),
                self.t("Discard unsaved changes?", "تجاهل التغييرات غير المحفوظة؟"),
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            == QMessageBox.Yes
        )

    def translate(self):
        self.setLayoutDirection(self.t(Qt.LeftToRight, Qt.RightToLeft))
        self.setWindowTitle(self.t("Automation workflows", "أتمتة سير العمل"))
        for button, en, ar in self.buttons:
            button.setText(self.t(en, ar))
        self.keep.setText(self.t("Continue after a file fails", "متابعة بعد فشل ملف"))
        self.monitor_button.setText(self.t("Execution monitor", "مراقبة التنفيذ"))
        self.monitor.setWindowTitle(self.monitor_button.text())
        self.full.setText(self.t("Run Full Workflow", "تشغيل سير العمل الكامل"))
        self.run.setText(self.t("Run saved workflow", "تشغيل الملف المحفوظ"))
        self.cancel.setText(self.t("Cancel", "إلغاء"))
        self.language.setAccessibleName(self.t("Language", "اللغة"))
        self.editor.setAccessibleName(self.t("Workflow JSON", "ملف سير العمل"))
        self.bar.setAccessibleName(self.t("Workflow progress", "تقدم سير العمل"))
        self.builder.translate()
        self.tabs.setTabText(0, self.t("Visual builder", "الباني المرئي"))
        self.tabs.setTabText(1, self.t("Advanced JSON", "تحرير JSON"))
        self.refresh()

    def refresh(self):
        inputs = self.folder or self.t(
            f"{len(self.files)} files", f"{len(self.files)} ملفات"
        )
        self.selection.setText(f"{self.path}\n{inputs} → {self.output}")

    def open_file(self):
        if not self.may_replace():
            return
        path, _ = QFileDialog.getOpenFileName(
            self, self.windowTitle(), "", "JSON (*.json)"
        )
        if path:
            try:
                document = load_workflow(path, **self.options)
            except (ValueError, OSError):
                self.status.setText(self.t("Invalid workflow", "ملف غير صالح"))
                return
            self.editor.setPlainText(json.dumps(document, ensure_ascii=False, indent=2))
            self.path = path
            self.builder.fit()
            self.refresh()

    def save(self):
        path, _ = QFileDialog.getSaveFileName(
            self, self.windowTitle(), "", "JSON (*.json)"
        )
        if path:
            try:
                document = parse_workflow(self.editor.toPlainText(), **self.options)
                save_workflow(document, path, **self.options)
            except (ValueError, OSError):
                self.status.setText(
                    self.t(
                        "Check JSON and choose a new name", "راجع JSON واختر اسمًا جديدًا"
                    )
                )
                return
            self.editor.document().setModified(False)
            self.path = path
            self.builder.fit()
            self.refresh()

    def choose_files(self):
        files, _ = QFileDialog.getOpenFileNames(
            self, self.windowTitle(), "", "Data (*.csv *.gpkg)"
        )
        if files:
            self.folder, self.files = "", files
            self.refresh()

    def choose_folder(self):
        folder = QFileDialog.getExistingDirectory(self)
        if folder:
            self.files, self.folder = [], folder
            self.refresh()

    def choose_output(self):
        self.output = QFileDialog.getExistingDirectory(self) or self.output
        self.refresh()

    def clear(self):
        self.files, self.folder = [], ""
        self.refresh()

    def start(self):
        if self.task or self.disposed:
            return
        self.bar.setValue(0)
        self.builder.states.clear()
        self.builder.redraw()
        if not self.path or self.editor.document().isModified() or not self.output:
            self.status.setText(
                self.t(
                    "Save the workflow and choose an output folder",
                    "احفظ سير العمل واختر مجلد النتائج",
                )
            )
            return
        algorithm = QgsApplication.processingRegistry().algorithmById(
            "surveytools:workflow"
        )
        self.context = QgsProcessingContext()
        self.feedback = TaskFeedback(False)
        self.feedback.recovery = (None, "new", "resume")[self.recovery.currentIndex()]
        self.remember_session()
        self.monitor.start(self.feedback)
        params = {
            "WORKFLOW": self.path,
            "OUTPUT": self.output,
            "CONTINUE": self.keep.isChecked(),
            "FILES": self.files,
            "FOLDER": self.folder,
        }
        self.task = QgsProcessingAlgRunnerTask(
            algorithm, params, self.context, self.feedback
        )
        self.task.executed.connect(self.finished_run)
        self._runner = self.task
        self._reaper.start()
        self.feedback.detail.connect(self.detail, Qt.QueuedConnection)
        self.feedback.progressChanged.connect(self.progress, Qt.QueuedConnection)
        self.settings.setEnabled(False)
        self.cancel.setEnabled(True)
        self.status.setText(self.t("Checking inputs…", "جارٍ فحص المدخلات…"))
        QgsApplication.taskManager().addTask(self.task)

    def detail(self, text):
        if self.task and self.sender() in (None, self.feedback):
            self.status.setText(text)
            if " — " in text:
                self.builder.states = {text.split(" — ")[-1].split(" ")[0]: "running"}
                self.builder.redraw()

    def progress(self, percent):
        if self.task and self.sender() in (None, self.feedback):
            self.bar.setValue(min(99, int(percent)))

    def stop(self):
        if self.task:
            self.task.cancel()
            self.cancel.setEnabled(False)

    def reject(self):
        if self.task:
            self.stop()
        elif self.may_replace():
            super().reject()

    def runner_disposed(self):
        # Cancellation while queued can dispose the runner without executed.
        from qgis.PyQt import sip

        if self._runner is None or not sip.isdeleted(self._runner):
            return
        self._runner = None
        self._reaper.stop()
        if self.task is not None and sip.isdeleted(self.task):
            self.finished_run(False, {"interrupted": True})
        if self.disposed:
            self._finalize()

    def unload(self, release):
        """Permanent teardown. Call release once no runner can use the provider."""
        self.disposed = True
        self._release = release
        self.monitor.hide()
        self.hide()
        if self._runner is None:
            self._finalize()
        else:
            # The reaper finalizes after the host has destroyed the task.
            self.stop()

    def _finalize(self):
        release, self._release = self._release, None
        if release:
            release()
            self.deleteLater()

    def finished_run(self, ok, results):
        if self.feedback.isCanceled():
            message = self.t("Cancelled", "تم الإلغاء")
        elif ok:
            self.bar.setValue(100)
            message = self.t("Completed", "اكتمل التشغيل")
        else:
            message = self.t(
                "Failed. Check inputs, unused names and output folder.",
                "فشل التشغيل. راجع المدخلات والأسماء ومجلد النتائج.",
            )
        from .home import remember

        remember(
            20 if self.files or self.folder else 19,
            "cancelled"
            if self.feedback.isCanceled()
            else "success"
            if ok
            else "failed",
        )
        outcome = self.feedback.outcome
        if ok and not self.feedback.isCanceled():
            self.remember_session(True)
        else:
            self.discover()
        self.monitor.finish(
            "Interrupted"
            if (results or {}).get("interrupted") and not self.feedback.isCanceled()
            else "Cancelled"
            if self.feedback.isCanceled()
            else "Completed"
            if ok
            else "Failed",
            outcome,
        )
        self.builder.states.clear()
        if outcome:
            for record in outcome["files"]:
                for step in record["steps"]:
                    if self.builder.states.get(step["id"]) != "failed":
                        self.builder.states[step["id"]] = step["status"]
            for record in outcome["files"]:
                failure = next(
                    (step for step in record["steps"] if step["status"] == "failed"),
                    None,
                )
                if failure:
                    message = (
                        self.t("Failed", "فشل")
                        + f" — {failure['id']} — {failure['error']}"
                    )
                    break
            message += " — " + outcome.get("report", "workflow-report.json")
        elif not self.feedback.isCanceled() and self.feedback.last_text:
            message = self.feedback.last_text
        self.builder.redraw()
        self.status.setText(message)
        self.cancel.setEnabled(False)
        self.settings.setEnabled(True)
        self.task = self.context = self.feedback = None

    def checkpoint(self):
        from pathlib import Path
        from .recovery import read

        path = Path(self.output) / "survey-checkpoint.json"
        try:
            if not self.output or self.task:
                return
            state = read(path)
            msg = (
                self.t("Completed steps", "خطوات مكتملة")
                + f" {len(state['done'])}\n"
                + self.t(
                    "Resume with identical inputs. Restart in a fresh directory. Discard checkpoint only?",
                    "استكمل بنفس البيانات أو ابدأ في مجلد جديد. حذف نقطة الاستعادة فقط؟",
                )
            )
            if (
                QMessageBox.question(
                    self,
                    "Recovery / الاستعادة",
                    msg,
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.No,
                )
                == QMessageBox.Yes
                and read(path) == state
            ):
                from .recovery import acquire

                with acquire(path.parent):
                    if read(path) == state:
                        path.unlink()
                        self.remember_session(True)
        except (ValueError, OSError):
            self.status.setText(
                self.t(
                    "Missing or invalid checkpoint",
                    "نقطة الاستعادة غير موجودة أو تالفة",
                )
            )

    def review_changes(self):
        from .review_table import open_review

        try:
            open_review(self)
        except (KeyError, TypeError, ValueError, OSError) as exc:
            self.builder.error(str(exc))

    def full_workflow(self):
        from .wizard import ProjectWizard

        if not self.task and self.may_replace():
            wizard = ProjectWizard(self)
            wizard.exec_()
            wizard.deleteLater()
