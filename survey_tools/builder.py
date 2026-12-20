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

    def keyPressEvent(self, event):
        from qgis.PyQt.QtGui import QKeySequence

        for shortcut, action in (
            (QKeySequence.Copy, "copy"),
            (QKeySequence.Paste, "paste"),
            (QKeySequence.Delete, "delete"),
        ):
            if event.matches(shortcut):
                self.owner.arrange(action)
                return
        if event.matches(QKeySequence.Undo):
            self.owner.dialog.editor.undo()
        elif event.matches(QKeySequence.Redo):
            self.owner.dialog.editor.redo()
        elif event.key() == Qt.Key_F:
            self.owner.fit()
        else:
            super().keyPressEvent(event)

    def dragEnterEvent(self, event):
        if event.mimeData().hasFormat(MIME):
            event.acceptProposedAction()

    dragMoveEvent = dragEnterEvent

    def dropEvent(self, event):
        name = bytes(event.mimeData().data(MIME)).decode(errors="replace")
        if name in self.owner.registry:
            event.acceptProposedAction()
            self.owner.configure(name, position=self.mapToScene(event.pos()))

    def hit(self, pos):
        item = self.itemAt(pos)
        while item and item.data(0) is None:
            item = item.parentItem()
        return item

    def mousePressEvent(self, event):
        item = self.hit(event.pos())
        if item and item.data(1):
            if event.button() == Qt.RightButton and not item.data(1).startswith(">"):
                self.owner.disconnect_port(item.data(0), item.data(1))
                event.accept()
                return
            self.port = item.data(0), item.data(1)
            event.accept()
            return
        self.dragged = bool(item and item.flags() & QGraphicsItem.ItemIsMovable)
        super().mousePressEvent(event)
        if self.dragged and item.data(2):
            for other in self.scene().items():
                if other.data(2) == item.data(2):
                    other.setSelected(True)

    def mouseReleaseEvent(self, event):
        if self.port:
            start, self.port = self.port, None
            item = self.hit(event.pos())
            if item and item.data(1):
                self.owner.connect_ports(start, (item.data(0), item.data(1)))
            return
        super().mouseReleaseEvent(event)
        if getattr(self, "dragged", False):
            self.dragged = False
            self.owner.arrange("move")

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
        self.canvas.setAccessibleName("Workflow graph / مخطط سير العمل")
        row.addWidget(self.canvas, 1)
        self.notice = QLabel()
        self.notice.setTextFormat(Qt.PlainText)
        layout.addWidget(self.notice)
        for items in [
            [
                (en, ar, lambda checked=False, a=a: self.arrange(a))
                for a, en, ar in [
                    ("manual", "Auto ↔ Free", "تلقائي ↔ حر"),
                    ("snap", "Snap", "شبكة"),
                    ("align", "Align", "محاذاة"),
                    ("group", "Group", "مجموعة"),
                    ("note", "Note", "تعليق"),
                    ("copy", "Copy", "نسخ"),
                    ("paste", "Paste", "لصق"),
                    ("delete", "Delete", "حذف المحدد"),
                ]
            ],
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
                ("Export v1", "تصدير قديم", self.legacy),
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

    def arrange(self, action, point=None):
        try:
            doc = self.read()
        except ValueError as exc:
            self.error(str(exc))
            return
        steps = doc["steps"]
        if not steps:
            return
        selected = sorted(n.data(0) for n in self.canvas.scene().selectedItems())
        view = doc.setdefault("visual", dict(manual=False, snap=False, nodes={}))
        nodes = view["nodes"]

        def entry(i):
            return nodes.setdefault(
                steps[i]["id"],
                dict(x=260 * (i % 3), y=155 * (i // 3), note="", group=""),
            )

        if action in ("snap", "manual"):
            view[action] = not view[action]
        elif action == "paste":
            names = {}
            for step in deepcopy(getattr(self, "clipboard", [])):
                old = step["id"]
                step["id"] = names[old] = self.next_id(steps)
                for k, v in step["params"].items():
                    if k == "destination":
                        from pathlib import Path

                        step["params"][k] = (
                            Path(v)
                            .with_name(step["id"] + "_" + Path(v).name)
                            .as_posix()
                        )
                    if isinstance(v, dict) and "step" in v:
                        v["step"] = names.get(v["step"], v["step"])
                steps.append(step)
        elif not selected:
            return
        elif action == "copy":
            self.clipboard = [deepcopy(steps[i]) for i in selected]
            return
        elif action == "delete":
            for i in reversed(selected):
                nodes.pop(steps.pop(i)["id"], None)
            if not steps:
                self.reset()
                return
        elif action in ("group", "note"):
            from qgis.PyQt.QtWidgets import QInputDialog

            value, ok = QInputDialog.getText(
                self, action, self.dialog.t("Label", "العنوان")
            )
            if not ok:
                return
            for i in selected:
                entry(i)[action] = value[:100]
        elif action == "align":
            view["manual"] = True
            y = entry(selected[0])["y"]
            for j, i in enumerate(selected):
                entry(i).update(y=y, x=entry(selected[0])["x"] + 260 * j)
        elif action == "move" and view["manual"]:
            for node in self.canvas.scene().selectedItems():
                i = node.data(0)
                unit = 20 if view["snap"] else 1
                if (
                    steps[i]["id"] not in nodes
                    and node.x() == 260 * (i % 3)
                    and node.y() == 155 * (i // 3)
                ):
                    continue
                entry(i).update(
                    x=round(node.x() / unit) * unit, y=round(node.y() / unit) * unit
                )
            if doc == self.read():
                return
        else:
            return
        self.commit(doc)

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

    def legacy(self):
        from qgis.PyQt.QtWidgets import QFileDialog
        from .workflow import save_workflow

        try:
            doc = self.read()
            doc.pop("visual", None)
            path, _ = QFileDialog.getSaveFileName(
                self, "Export v1", "", "JSON (*.json)"
            )
            if path:
                save_workflow(doc, path, **self.dialog.options)
        except (ValueError, OSError) as exc:
            self.error(str(exc))

    def graph(self):
        text = self.dialog.editor.toPlainText()
        if '"disconnected"' not in text:
            return self.read()
        doc = json.loads(text)
        try:
            validated = deepcopy(doc)
            for step in validated["steps"]:
                for k, v in step["params"].items():
                    if (
                        self.registry[step["operation"]].parameters.get(k)
                        in ("layer", "rows")
                        and isinstance(v, dict)
                        and v.get("disconnected") is True
                    ):
                        del v["disconnected"]
            plan(validated, **self.dialog.options)
        except (KeyError, AttributeError, TypeError) as exc:
            raise ValueError("Invalid draft") from exc
        return doc

    def disconnect_port(self, index, key):
        try:
            doc = self.read()
            doc["steps"][index]["params"][key]["disconnected"] = True
            self.replace(json.dumps(doc, ensure_ascii=False, indent=2))
        except ValueError as exc:
            self.error(str(exc))

    def connect_ports(self, a, b):
        doc = self.graph()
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

    def configure(self, name=None, index=None, position=None):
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
                    if position is not None and doc.get("visual", {}).get("manual"):
                        doc["visual"]["nodes"][current["id"]] = dict(
                            x=int(position.x()), y=int(position.y()), note="", group=""
                        )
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
            doc = self.graph()
            steps = doc["steps"]
        except ValueError as exc:
            self.error(str(exc))
            return
        self.notice.setStyleSheet("")
        self.notice.setText(
            self.dialog.t(
                "Drag an operation here. Double-click to edit. Right-click gold to detach. Drag teal to reconnect.",
                "اسحب عملية هنا. انقر مرتين للتعديل. يمين على الذهبي للفصل. اسحب من الأخضر للتوصيل.",
            )
        )
        ports = {}
        for i, step in enumerate(steps):
            x, y = 260 * (i % 3), 155 * (i // 3)
            sid = step["id"]
            view = doc.get("visual", {})
            loc = view.get("nodes", {}).get(sid, {})
            if view.get("manual") and loc:
                x, y = loc["x"], loc["y"]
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
            node.setFlag(QGraphicsItem.ItemIsMovable, view.get("manual", False))
            node.setData(2, loc.get("group", ""))

            def text(line, dy):
                item = scene.addSimpleText(line)
                item.setParentItem(node)
                item.setBrush(QColor("#ffffff"))
                item.setPos(12, dy)
                item.setAcceptedMouseButtons(Qt.NoButton)

            text(f"{i + 1}   {sid[:20]}", 6)
            text(step["operation"], 29)
            note = (loc.get("group", "") + " " + loc.get("note", "")).strip()
            text(status or note[:18], 88)
            node.setToolTip(sid + " " + note)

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
                    if value.get("disconnected"):
                        self.error(
                            self.dialog.t(
                                "Reconnect red port or Undo",
                                "وصل المدخل الأحمر أو تراجع",
                            )
                        )
                        port(key, 0, offset, "#dc4030")
                        text(key, offset - 6)
                        offset += 21
                        continue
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
