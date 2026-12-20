"""Read-only map navigation, explicit decisions recorded in the workflow."""

import json
from pathlib import Path
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtWidgets import (
    QDialog,
    QTableWidget,
    QTableWidgetItem,
    QFileDialog,
    QComboBox,
    QVBoxLayout,
    QPushButton,
    QDialogButtonBox,
)
from qgis.core import QgsVectorLayer
from qgis.gui import QgsMapCanvas


class Decisions(QDialog):
    def __init__(self, parent, source):
        super().__init__(parent)
        t = parent.t
        self.rows = json.loads(source.read_text(encoding="utf8"))["rows"]
        self.resize(980, 680)
        self.setWindowTitle(
            t("Approve checked corrections only", "وافق على التعديلات المحددة بس")
        )
        layout = QVBoxLayout(self)
        self.filters = {}
        for key, title in (
            ("severity", t("All severities", "كل المستويات")),
            ("category", t("All categories", "كل الأنواع")),
        ):
            box = QComboBox()
            box.addItems([title] + sorted({r[key] for r in self.rows}))
            layout.addWidget(box)
            self.filters[key] = box
            box.currentIndexChanged.connect(self.filter_rows)
        safe = QPushButton(
            t("Select safe only (all rows)", "اختيار الآمن فقط لكل الصفوف")
        )
        safe.clicked.connect(self.select_safe)
        layout.addWidget(safe)
        keys = "fid severity category field original proposed reason action".split()
        self.table = QTableWidget(len(self.rows), len(keys))
        self.table.setHorizontalHeaderLabels(
            t(keys, "رقم شدة نوع حقل قبل بعد سبب قرار".split())
        )
        layout.addWidget(self.table, 2)
        for i, r in enumerate(self.rows):
            for j, k in enumerate(keys):
                cell = QTableWidgetItem(str(r[k]))
                cell.setFlags(Qt.ItemIsSelectable | Qt.ItemIsEnabled)
                if not j and r["action"] in ("safe", "approval"):
                    cell.setFlags(cell.flags() | Qt.ItemIsUserCheckable)
                    cell.setCheckState(Qt.Unchecked)
                self.table.setItem(i, j, cell)
        markers = source.with_name("issues.gpkg")
        if markers.is_file():
            self.layer = QgsVectorLayer(str(markers), "Issues", "ogr")
            if self.layer.isValid() and "source_id" in self.layer.fields().names():
                self.canvas = QgsMapCanvas(self)
                self.canvas.setDestinationCrs(self.layer.crs())
                self.canvas.setLayers([self.layer])
                self.canvas.setExtent(self.layer.extent())
                layout.addWidget(self.canvas, 1)
                self.table.cellClicked.connect(self.zoom)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def zoom(self, i):
        fid = self.rows[i]["fid"]
        self.layer.selectByIds(
            [f.id() for f in self.layer.getFeatures() if f["source_id"] == str(fid)]
        )
        if self.layer.selectedFeatureCount():
            self.canvas.zoomToSelected(self.layer)

    def filter_rows(self):
        for i, r in enumerate(self.rows):
            self.table.setRowHidden(
                i,
                any(
                    box.currentIndex() and box.currentText() != r[k]
                    for k, box in self.filters.items()
                ),
            )

    def select_safe(self):
        for i, r in enumerate(self.rows):
            if r["action"] in ("safe", "approval"):
                self.table.item(i, 0).setCheckState(
                    Qt.Checked if r["action"] == "safe" else Qt.Unchecked
                )

    def tokens(self):
        return [
            r["token"]
            for i, r in enumerate(self.rows)
            if self.table.item(i, 0).checkState() == Qt.Checked
        ]


def open_review(parent):
    from qgis.PyQt.QtWidgets import QInputDialog

    t = parent.t
    doc = parent.builder.read()
    steps = {s["id"]: s["params"] for s in doc["steps"] if s["operation"] == "clean"}
    if not steps:
        raise ValueError(t("Open a cleaning workflow", "افتح سير تنظيف"))
    step, ok = QInputDialog.getItem(
        parent,
        "Review",
        t("Step to apply decisions", "خطوة تطبيق القرارات"),
        list(steps),
        0,
        False,
    )
    if ok:
        path, _ = QFileDialog.getOpenFileName(
            parent, "Preview", parent.output, "report.json (report.json)"
        )
        if path:
            view = Decisions(parent, Path(path))
            if view.exec_():
                steps[step]["options"].update(
                    approved=True, mode="advanced", accepted=view.tokens()
                )
                parent.builder.commit(doc)
