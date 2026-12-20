"""One modeless monitor per automation editor. No persistent paths or data."""

from collections import Counter
from datetime import datetime
import json
from pathlib import Path
from threading import Event
from time import monotonic, process_time
from uuid import uuid4
from qgis.PyQt.QtCore import QSettings, QTimer, QUrl
from qgis.PyQt.QtGui import QDesktopServices
from qgis.PyQt.QtWidgets import (
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QVBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
)
from .home import KEY
from .workflow import _new_file


def estimate(rows, position):
    from statistics import median

    done, total, size = position
    if done < size * 3 or len(rows) != done or done >= total:
        return "Estimating / جاري التقدير"
    start = (done // size - 3) * size
    samples = rows[start : start + 3 * size]
    durations = [
        sum(r["duration_s"] for r in samples[i : i + size])
        for i in range(0, 3 * size, size)
    ]
    if (
        any(r["status"] != "success" for r in samples)
        or min(durations) < 0.1
        or max(durations) > 1.25 * min(durations)
    ):
        return "Unavailable / غير متاح"
    rest = sum(r["duration_s"] for r in rows[start + 3 * size :])
    return f"≈ {max(0, round(median(durations) * ((total - done + done % size) // size) - rest))} s"


class Monitor(QDialog):
    def __init__(self, editor):
        super().__init__(editor)
        self.editor = editor
        self.resize(720, 450)
        box = QVBoxLayout(self)
        self.info = QPlainTextEdit()
        self.info.setReadOnly(True)
        box.addWidget(self.info)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Filter by workflow code, ID or status / بحث")
        self.search.textChanged.connect(self.refresh)
        box.addWidget(self.search)
        self.history = QPlainTextEdit()
        self.history.setReadOnly(True)
        box.addWidget(self.history)
        line = QHBoxLayout()
        box.addLayout(line)
        line.addWidget(QLabel("Retain / الاحتفاظ"))
        self.limit = QSpinBox()
        self.limit.setRange(1, 200)
        self.limit.setValue(QSettings().value(KEY + "limit", 30, type=int))
        self.limit.valueChanged.connect(self.trim)
        line.addWidget(self.limit)
        self.controls = {}
        for name, function in [
            ("Pause ↔ Resume / إيقاف مؤقت", self.toggle),
            ("Cancel / إلغاء", editor.stop),
            ("Folder / النتائج", self.folder),
            ("Retry / إعادة", self.retry),
            ("Export / تصدير", self.export),
            ("Clear / مسح", self.clear),
        ]:
            button = QPushButton(name)
            button.clicked.connect(function)
            line.addWidget(button)
            self.controls[name] = button
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.rows = []
        self.refresh()

    def start(self, feedback):
        import hashlib

        self.code = hashlib.sha256(Path(self.editor.path).name.encode()).hexdigest()[
            :10
        ]
        self.run_id = uuid4().hex
        self.start_time = datetime.now().astimezone().isoformat(timespec="seconds")
        self.started = monotonic()
        self.cpu = process_time()
        self.rows = []
        self.signature = (
            self.editor.path,
            self.editor.output,
            tuple(self.editor.files),
            self.editor.folder,
        )
        self.retry_ready = False
        self.state = (
            "Resumed" if getattr(feedback, "recovery", None) == "resume" else "Pending"
        )
        feedback.pause = Event()
        feedback.waiting = Event()
        feedback.events.connect(self.event_row)
        self.timer.start(500)

    def event_row(self, entry):
        if self.sender() is not None and (
            self.sender() is not self.editor.feedback or not self.timer.isActive()
        ):
            return
        self.rows.append(entry)
        self.state = "Running"

    def toggle(self):
        if self.editor.task:
            event = self.editor.feedback.pause
            if event.is_set():
                event.clear()
                self.state = "Resumed"
            else:
                event.set()

    def tick(self):
        if not self.editor.task:
            return
        feedback = self.editor.feedback
        state = "Paused" if feedback.waiting.is_set() else self.state
        if state == "Pending" and feedback.last_text:
            state = "Running"
        dt = monotonic() - self.started
        resources = f"Process CPU {process_time() - self.cpu:.2f}s"
        try:
            resources += (
                " · RSS "
                + Path("/proc/self/status")
                .read_text()
                .split("VmRSS:")[1]
                .splitlines()[0]
            )
        except (IndexError, OSError):
            pass
        if hasattr(feedback, "position") and state == "Running":
            resources += " · ETA " + estimate(self.rows, feedback.position)
        self.display(
            state,
            f"{resources} · {dt:.1f}s · {self.editor.bar.value()}%\n{feedback.last_text}",
        )

    def display(self, state, detail):
        e = self.editor
        counts = Counter(r["status"] for r in self.rows)
        warnings = sum(r.get("counts", {}).get("Warning", 0) for r in self.rows)
        detail += f" · Warnings {warnings}"
        self.info.setPlainText(
            f"{self.run_id}  {self.start_time}\n{Path(e.path).name} [{self.code}] → {e.output}\n{state}  {detail}\n"
            + "  ".join(
                f"{s} {counts[s]}"
                for s in ("success", "failed", "skipped", "cancelled")
            )
            + "\n"
            + "\n".join(
                f"{r['id']} {r['status']} {r['error']}" for r in self.rows[-50:]
            )
        )

    def finish(self, state, outcome):
        if not hasattr(self, "started"):
            return
        self.timer.stop()
        self.retry_ready = (
            state in ("Cancelled", "Failed", "Interrupted")
            and (Path(self.editor.output) / "survey-checkpoint.json").is_file()
        )
        if outcome:
            self.rows = [s for f in outcome["files"] for s in f["steps"]]
        if state == "Failed" and any(r["status"] == "success" for r in self.rows):
            state = "Partial / فشل جزئي"
        self.display(state, f"{monotonic() - self.started:.1f}s")
        self.record = dict(
            workflow=self.code,
            id=self.run_id,
            state=state,
            time=self.start_time,
            steps=[
                {k: r[k] for k in ("status", "duration_s", "error")} for r in self.rows
            ],
        )
        if QSettings().value(KEY + "enabled", False, type=bool):
            self.trim(self.limit.value(), [dict(self.record, steps=len(self.rows))])
        self.refresh()

    def saved(self):
        try:
            items = json.loads(QSettings().value(KEY + "monitor", "[]"))
            return items if isinstance(items, list) else []
        except (TypeError, ValueError):
            return []

    def trim(self, n, new=None):
        QSettings().setValue(KEY + "limit", n)
        QSettings().setValue(
            KEY + "monitor", json.dumps(((new or []) + self.saved())[:n])
        )
        self.refresh()

    def refresh(self):
        self.history.setPlainText(
            "\n".join(
                line
                for line in map(json.dumps, self.saved())
                if self.search.text().lower() in line.lower()
            )
        )

    def clear(self):
        QSettings().remove(KEY + "monitor")
        self.refresh()

    def retry(self):
        e = self.editor
        if e.task:
            return
        if not getattr(self, "retry_ready", False) or self.signature != (
            e.path,
            e.output,
            tuple(e.files),
            e.folder,
        ):
            self.info.setPlainText(
                e.t(
                    "Select the original inputs and Resume or retry",
                    "اختر نفس الملفات ووضع الاستكمال",
                )
            )
            return
        e.recovery.setCurrentIndex(2)
        e.start()

    def folder(self):
        if self.editor.output:
            QDesktopServices.openUrl(QUrl.fromLocalFile(self.editor.output))

    def export(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "Export / تصدير", "", "JSON (*.json)"
        )
        if path:
            try:
                with _new_file(Path(path)) as stream:
                    json.dump(getattr(self, "record", {}), stream)
            except OSError:
                self.history.setPlainText("Choose a new file / اختر ملف جديد")
