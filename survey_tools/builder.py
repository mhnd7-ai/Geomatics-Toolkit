"""A visual projection of version 1 JSON, with a single document undo stack."""

import json
from copy import deepcopy

from qgis.PyQt.QtCore import Qt, QPointF, QMimeData
from qgis.PyQt.QtGui import QColor, QDrag, QPainter, QPainterPath, QPen, QTextCursor
from qgis.PyQt.QtWidgets import (
    QWidget,
    QHBoxLayout,
    QVBoxLayout,
    QGraphicsView,
    QGraphicsScene,
    QListWidget,
    QLineEdit,
    QPushButton,
    QComboBox,
    QDialog,
    QSpinBox,
    QFormLayout,
    QDialogButtonBox,
    QMessageBox,
    QLabel,
    QGraphicsItem,
)
from .workflow import parse_workflow, plan

MIME = "application/x-survey-operation"


class Library(QListWidget):
    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Enter, Qt.Key_Return):
            item = self.currentItem()
            if item and not item.isHidden():
                self.itemActivated.emit(item)
            event.accept()
            return
        super().keyPressEvent(event)

    def startDrag(self, actions):
        drag = QDrag(self)
        data = QMimeData()
        data.setData(MIME, self.currentItem().text().encode())
        drag.setMimeData(data)
        drag.exec_(Qt.CopyAction)


class Canvas(QGraphicsView):
    port = None

    def __init__(self, owner):
        super().__init__(QGraphicsScene(owner), owner)
        self.owner = owner
        self.setLayoutDirection(Qt.LeftToRight)
        self.setRenderHint(QPainter.Antialiasing)
        self.setDragMode(self.ScrollHandDrag)
        self.setAcceptDrops(True)
        self.setMinimumHeight(220)

    def dragEnterEvent(self, event):
        if event.mimeData().hasFormat(MIME):
            event.acceptProposedAction()

    dragMoveEvent = dragEnterEvent

    def dropEvent(self, event):
        name = bytes(event.mimeData().data(MIME)).decode(errors="replace")
        if name in self.owner.registry:
            event.acceptProposedAction()
            self.owner.configure(name)

    def hit(self, pos):
        item = self.itemAt(pos)
        while item and item.data(0) is None:
            item = item.parentItem()
        return item

    def mousePressEvent(self, event):
        item = self.hit(event.pos())
        if item and item.data(1):
            self.port = item.data(0), item.data(1)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if self.port:
            start, self.port = self.port, None
            item = self.hit(event.pos())
            if item and item.data(1):
                self.owner.connect_ports(start, (item.data(0), item.data(1)))
            return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        item = self.hit(event.pos())
        if item:
            self.owner.configure(index=item.data(0))

    def wheelEvent(self, event):
        if event.modifiers() & Qt.ControlModifier:
            self.owner.zoom(1.2 if event.angleDelta().y() > 0 else 1 / 1.2)
        else:
            super().wheelEvent(event)


class Builder(QWidget):
    def __init__(self, dialog):
        super().__init__(dialog)
        self.dialog = dialog
        self.registry = dialog.options["registry"]
        self.states = {}
        self.controls = []
        layout = QVBoxLayout(self)
        self.templates = QComboBox()
        layout.addWidget(self.templates)
        self.templates.activated.connect(self.template)
        row = QHBoxLayout()
        layout.addLayout(row)
        left = QVBoxLayout()
        row.addLayout(left)
        self.search = QLineEdit()
        self.library = Library()
        self.library.setMaximumWidth(175)
        self.search.setMaximumWidth(175)
        self.library.addItems(sorted(self.registry))
        self.library.setDragEnabled(True)
        self.library.itemActivated.connect(lambda item: self.configure(item.text()))
        self.search.textChanged.connect(self.filter)
        left.addWidget(self.search)
        left.addWidget(self.library)
        self.canvas = Canvas(self)
        row.addWidget(self.canvas, 1)
        self.notice = QLabel()
        self.notice.setTextFormat(Qt.PlainText)
        layout.addWidget(self.notice)
        for items in [
            [
                ("Add", "إضافة", self.add),
                ("Edit", "تعديل", self.edit),
                ("Copy step", "نسخ خطوة", lambda: self.change("copy")),
                ("Remove", "حذف", lambda: self.change("remove")),
                ("↑", "↑", lambda: self.change("up")),
                ("↓", "↓", lambda: self.change("down")),
                ("Reset", "مسح", self.reset),
            ],
            [
                ("Undo", "تراجع", dialog.editor.undo),
                ("Redo", "إعادة", dialog.editor.redo),
                ("−", "−", lambda: self.zoom(0.8)),
                ("+", "+", lambda: self.zoom(1.25)),
                ("Fit", "احتواء", self.fit),
                ("Preview", "معاينة", self.preview),
            ],
        ]:
            bar = QHBoxLayout()
            layout.addLayout(bar)
            for en, ar, action in items:
                button = QPushButton()
                button.clicked.connect(action)
                button.setAutoDefault(False)
                self.controls.append((button, en, ar))
                bar.addWidget(button)
        self.translate()

    def translate(self):
        t = self.dialog.t
        for button, en, ar in self.controls:
            button.setText(t(en, ar))
        self.search.setPlaceholderText(t("Search operations", "ابحث في العمليات"))
        self.search.setAccessibleName(self.search.placeholderText())
        self.templates.setAccessibleName(t("Workflow templates", "قوالب سير العمل"))
        self.library.setAccessibleName(t("Operations", "العمليات"))
        self.canvas.setAccessibleName(t("Workflow diagram", "مخطط سير العمل"))
        for button, symbol, _ in self.controls:
            name = {
                "↑": t("Move step up", "نقل الخطوة لأعلى"),
                "↓": t("Move step down", "نقل الخطوة لأسفل"),
                "−": t("Zoom out", "تصغير"),
                "+": t("Zoom in", "تكبير"),
            }.get(symbol)
            if name:
                button.setAccessibleName(name)
                button.setToolTip(name)
        self.templates.clear()
        self.templates.addItems(
            [
                t("Templates…", "القوالب…"),
                t("Survey validation", "فحص الرفع"),
                t("Transform and export", "تحويل وتصدير"),
                t("Repeat survey", "مقارنة رفعتين"),
                t("Neighborhoods", "الأحياء"),
                t("Areas and lengths", "المساحات والأطوال"),
            ]
        )
        self.redraw()

    def filter(self, text):
        for i in range(self.library.count()):
            item = self.library.item(i)
            item.setHidden(text.casefold() not in item.text().casefold())

    def template(self, index):
        from .templates import TEMPLATES

        if index and self.dialog.may_replace():
            self.commit(deepcopy(TEMPLATES[index - 1]))
            self.dialog.path = ""
            self.dialog.refresh()
            self.fit()
        self.templates.setCurrentIndex(0)

    def reset(self):
        if self.dialog.may_replace():
            self.replace("")
            self.dialog.path = ""
            self.dialog.refresh()

    def replace(self, text):
        cursor = self.dialog.editor.textCursor()
        cursor.select(QTextCursor.Document)
        cursor.insertText(text)
        self.dialog.editor.document().setModified(True)

    def read(self):
        text = self.dialog.editor.toPlainText()
        if not text.strip():
            return {"version": 1, "steps": []}
        return parse_workflow(text, **self.dialog.options)

    def commit(self, document):
        try:
            plan(document, **self.dialog.options)
        except ValueError as exc:
            self.error(str(exc))
            return False
        self.replace(json.dumps(document, ensure_ascii=False, indent=2))
        return True

    def error(self, detail):
        self.notice.setStyleSheet("color:#dc604d")
        self.notice.setText(
            self.dialog.t("Invalid step or dependency", "خطوة أو توصيل غير صالح")
            + " — "
            + detail
        )

    def selected(self):
        items = self.canvas.scene().selectedItems()
        if items:
            return items[0].data(0)
        self.error(self.dialog.t("Select a node", "اختر خطوة"))

    def add(self):
        if self.library.currentItem():
            self.configure(self.library.currentItem().text())

    def edit(self):
        index = self.selected()
        if index is not None:
            self.configure(index=index)

    def change(self, action):
        index = self.selected()
        if index is None:
            return
        doc = self.read()
        steps = doc["steps"]
        if action == "remove":
            steps.pop(index)
            if not steps:
                self.reset()
                return
        elif action == "copy":
            item = deepcopy(steps[index])
            item["id"] = self.next_id(steps)
            if "destination" in item["params"]:
                item["params"]["destination"] = (
                    item["id"] + "_" + item["params"]["destination"]
                )
            steps.insert(index + 1, item)
        else:
            other = index + (-1 if action == "up" else 1)
            if not 0 <= other < len(steps):
                return
            steps[index], steps[other] = steps[other], steps[index]
        self.commit(doc)

    @staticmethod
    def next_id(steps):
        used = {s["id"] for s in steps}
        return next(
            "step" + str(i)
            for i in range(1, len(steps) + 2)
            if "step" + str(i) not in used
        )

    def connect_ports(self, a, b):
        doc = self.read()
        steps = doc["steps"]
        if b[1].startswith(">"):
            a, b = b, a
        i, output = a
        j, key = b
        if not output.startswith(">") or key.startswith(">") or i >= j:
            self.error(self.dialog.t("Connect forward only", "التوصيل للأمام فقط"))
            return False
        steps[j]["params"][key] = {"step": steps[i]["id"], "output": output[1:]}
        return self.commit(doc)

    def configure(self, name=None, index=None):
        try:
            doc = self.read()
        except ValueError as exc:
            self.error(str(exc))
            return
        steps = doc["steps"]
        current = (
            steps[index]
            if index is not None
            else dict(id=self.next_id(steps), operation=name, params={})
        )
        name = current["operation"]
        box = QDialog(self)
        box.setWindowTitle(name)
        form = QFormLayout(box)
        identifier = QLineEdit(current["id"])
        identifier.setReadOnly(index is not None)
        form.addRow("ID", identifier)
        getters = {}
        for key, kind in self.registry[name].parameters.items():
            value = current["params"].get(key)
            if kind in ("layer", "rows"):
                widget = QComboBox()
                for candidate in steps[:index]:
                    if kind in self.registry[candidate["operation"]].outputs:
                        widget.addItem(
                            candidate["id"], dict(step=candidate["id"], output=kind)
                        )
                if value:
                    widget.setCurrentText(value["step"])
                getters[key] = widget.currentData
            elif kind in ("grid", "crs"):
                widget = QSpinBox()
                widget.setRange(1, 999999)
                widget.setValue(value or 32635)
                getters[key] = widget.value
            elif kind.endswith("_options"):
                widget = QLineEdit(json.dumps(value or {}, ensure_ascii=False))
                getters[key] = lambda w=widget: json.loads(w.text())
            elif kind == "tolerance":
                widget = QLineEdit(str(value if value is not None else 0.02))
                getters[key] = lambda w=widget: float(w.text())
            else:
                widget = QLineEdit(value or "")
                getters[key] = widget.text
            form.addRow(f"{key} ({kind})", widget)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(box.accept)
        buttons.rejected.connect(box.reject)
        form.addRow(buttons)
        if box.exec_():
            try:
                current.update(
                    id=identifier.text(),
                    params={key: get() for key, get in getters.items()},
                )
                if index is None:
                    steps.append(current)
                self.commit(doc)
            except ValueError as exc:
                self.error(str(exc))
        box.deleteLater()

    def preview(self):
        try:
            doc = self.read()
            plan(doc, **self.dialog.options)
            QMessageBox.information(
                self,
                self.dialog.t("Execution order", "ترتيب التنفيذ"),
                "\n".join(f"{s['id']} → {s['operation']}" for s in doc["steps"]),
            )
        except ValueError as exc:
            self.error(str(exc))

    def zoom(self, factor):
        if 0.15 < self.canvas.transform().m11() * factor < 4:
            self.canvas.scale(factor, factor)

    def fit(self):
        bounds = self.canvas.scene().itemsBoundingRect()
        if not bounds.isEmpty():
            self.canvas.fitInView(bounds.adjusted(-12, -12, 12, 12), Qt.KeepAspectRatio)

    def redraw(self):
        scene = self.canvas.scene()
        scene.clear()
        try:
            steps = self.read()["steps"]
        except ValueError as exc:
            self.error(str(exc))
            return
        self.notice.setStyleSheet("")
        self.notice.setText(
            self.dialog.t(
                "Drag an operation here. Double-click to edit. Drag teal to gold to reconnect.",
                "اسحب عملية هنا. انقر مرتين للتعديل. اسحب من الأخضر للذهبي للتوصيل.",
            )
        )
        ports = {}
        for i, step in enumerate(steps):
            x, y = 260 * (i % 3), 155 * (i // 3)
            sid = step["id"]
            status = self.states.get(sid, "")
            color = {
                "failed": "#ac3832",
                "success": "#137964",
                "cancelled": "#915716",
                "running": "#3268b0",
            }.get(status, "#263f57")
            node = scene.addRect(
                0, 0, 210, 112, QPen(QColor("#7295ac"), 2), QColor(color)
            )
            node.setPos(x, y)
            node.setData(0, i)
            node.setFlag(QGraphicsItem.ItemIsSelectable)

            def text(line, dy):
                item = scene.addSimpleText(line)
                item.setParentItem(node)
                item.setBrush(QColor("#ffffff"))
                item.setPos(12, dy)
                item.setAcceptedMouseButtons(Qt.NoButton)

            text(f"{i + 1}   {sid[:20]}", 6)
            text(step["operation"], 29)
            text(status, 85)
            node.setToolTip(sid)

            def port(key, dx, dy, fill):
                item = scene.addEllipse(-7, -7, 14, 14, QPen(Qt.white), QColor(fill))
                item.setPos(x + dx, y + dy)
                item.setZValue(2)
                item.setToolTip(key)
                item.setData(0, i)
                item.setData(1, key)
                return item.pos()

            op = self.registry[step["operation"]]
            for output in op.outputs:
                ports[sid] = port(">" + output, 210, 55, "#13ba99")
            offset = 56
            for key, value in step["params"].items():
                if isinstance(value, dict) and "step" in value:
                    start = ports[value["step"]]
                    end = port(key, 0, offset, "#d19421")
                    text(key, offset - 6)
                    path = QPainterPath(start)
                    if end.x() - start.x() != 50 or end.y() - start.y() > 30:
                        path.lineTo(start + QPointF(20, 0))
                        channel = y - 13 if end.y() - start.y() > 30 else y + 130
                        path.lineTo(start.x() + 20, channel)
                        path.lineTo(end.x() - 20, channel)
                        path.lineTo(end - QPointF(20, 0))
                        path.lineTo(end)
                    else:
                        path.cubicTo(start + QPointF(30, 0), end - QPointF(30, 0), end)
                    scene.addPath(path, QPen(QColor("#30978d"), 2)).setZValue(-1)
                    offset += 21
        scene.setSceneRect(scene.itemsBoundingRect().adjusted(-30, -25, 30, 25))
