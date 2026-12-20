"""Bilingual project setup. Compile, preflight and submit to WorkflowDialog."""

import json
from pathlib import Path
from qgis.PyQt.QtWidgets import (
    QWizard,
    QWizardPage,
    QFormLayout,
    QComboBox,
    QLineEdit,
    QCheckBox,
    QFileDialog,
    QPushButton,
    QLabel,
    QHBoxLayout,
    QMessageBox,
)
from .presets import preset
from .workflow import Paths, plan, save_workflow


class ProjectWizard(QWizard):
    def __init__(self, editor):
        super().__init__(editor)
        self.editor = editor
        t = editor.t
        self.setWindowTitle(t("Run Full Workflow", "تشغيل سير العمل الكامل"))
        self.setButtonText(self.FinishButton, t("Run", "تشغيل"))
        self.resize(720, 540)

        def page(en, ar):
            w = QWizardPage()
            w.setTitle(t(en, ar))
            self.addPage(w)
            return QFormLayout(w)

        def picker(form, title, folder=False):
            row = QHBoxLayout()
            box = QLineEdit()
            row.addWidget(box)
            button = QPushButton("…")
            button.setAccessibleName(title)

            def choose():
                value = (
                    QFileDialog.getExistingDirectory(self, title)
                    if folder
                    else QFileDialog.getOpenFileName(
                        self, title, "", "CSV / GPKG (*.csv *.gpkg)"
                    )[0]
                )
                if value:
                    box.setText(value)

            button.clicked.connect(choose)
            row.addWidget(button)
            form.addRow(title, row)
            return box

        form = page("1 · Choose a project", "١ · اختار المشروع")
        self.kind = QComboBox()
        self.kind.addItems(
            [
                "A · XYZ / رفع مساحي",
                "B · Services / خدمات",
                "C · Parcels / قطع",
                "D · Repeat / مقارنة",
            ]
        )
        form.addRow(t("Workflow", "سير العمل"), self.kind)
        self.source = picker(
            form, t("Primary CSV or GeoPackage", "ملف الرفع أو الحزمة الجغرافية")
        )
        self.second = picker(
            form, t("D revisit or B service file", "ملف المقارنة أو الخدمات")
        )
        self.output = picker(form, t("Empty output folder", "مجلد نتائج فاضي"), True)
        self.name = QLineEdit("Project")
        form.addRow(t("Project name", "اسم المشروع"), self.name)
        self.saved = QLineEdit("project.json")
        form.addRow(
            t("New preset beside input", "ملف إعدادات جديد بجوار المدخل"), self.saved
        )
        form.addRow(
            QLabel(
                t(
                    "Keep both inputs in one directory. B can use a single GeoPackage.",
                    "خلي الملفين في مجلد واحد. الخدمات ممكن تكون جوّه نفس الحزمة.",
                )
            )
        )
        self.rules = page(
            "2 · Data declarations and checks", "٢ · إعدادات البيانات والتحقق"
        )
        self.fields = {}
        for key, title, default in [
            ("epsg", "Source EPSG / المصدر بالمتر", "32635"),
            ("target", "Target EPSG / الهدف", "4326"),
            ("datum", "Shared vertical reference / مرجع المناسيب", ""),
            ("horizontal", "Horizontal m / أفقي", ""),
            ("vertical", "Vertical m / رأسي", ""),
            ("areas", "Areas / الأحياء", "neighborhoods"),
            ("services", "Services / الخدمات", "schools"),
            ("district", "Name / اسم الحي", "district"),
            ("population", "Population / السكان", "population"),
            ("parcel", "Polygon / القطعة", "parcel"),
            ("near", "Near XY in source units / تقارب بالمتر", "0"),
        ]:
            self.fields[key] = QLineEdit(default)
            self.rules.addRow(title, self.fields[key])
        self.repair = QCheckBox(
            t(
                "Approve 2D same-type geometry repair on copies",
                "أوافق على إصلاح هندسة ثنائية الأبعاد في نسخة بنفس النوع",
            )
        )
        self.rules.addRow(self.repair)
        self.sliver = QLineEdit("0")
        self.rules.addRow("Ignore overlap ≤ m² / تجاهل تداخل حتى متر مربع", self.sliver)
        self.normalize = QComboBox()
        self.normalize.addItems(
            [
                "Trim / مسافات",
                "Approve uppercase / موافقة أحرف كبيرة",
                "Approve lowercase / موافقة أحرف صغيرة",
            ]
        )
        self.rules.addRow("Text / النصوص", self.normalize)
        self.kind.currentIndexChanged.connect(self.update_fields)
        self.update_fields()
        form = page("3 · Deliverables", "٣ · المخرجات")
        self.maps = QCheckBox(
            t(
                "Embed maps and include applicable atlas",
                "خرائط داخل التقارير وأطلس للخدمات",
            )
        )
        self.maps.setChecked(True)
        self.grid = QCheckBox(t("Coordinate grid", "شبكة إحداثيات"))
        self.extras = QCheckBox(
            t(
                "Additional data exports (CSV and applicable GPKG)",
                "تصدير البيانات كملفات إضافية",
            )
        )
        self.extras.setChecked(True)
        for item in (self.maps, self.grid, self.extras):
            form.addRow(item)
        self.dpi = QLineEdit("96")
        form.addRow("DPI (72–300)", self.dpi)
        self.organized = QCheckBox(
            t("Numbered folders and summary PDF", "مجلدات مرقمة وملخص PDF")
        )
        self.xlsx = QCheckBox(
            t("Additional feature workbook (A–C)", "ملف إكسل إضافي للمعالم A–C")
        )
        self.checkpoint = QCheckBox(t("Enable checkpoints", "حفظ نقاط استعادة"))
        self.checkpoint.setChecked(True)
        for option in (self.organized, self.xlsx, self.checkpoint):
            form.addRow(option)
        self.layout_type = QComboBox()
        self.layout_type.addItems(
            ["Map / خريطة", "Statistics / إحصاء", "Sample rows / عينة"]
        )
        form.addRow("Map layout / تصميم", self.layout_type)
        self.description = QLabel(
            t(
                "Mandatory checks block errors. Reports include PDF, CSV, JSON and XLSX. Restart in a fresh folder. Use Open JSON for recovery.",
                "الفحص بيوقف التشغيل عند الأخطاء. التقارير PDF وCSV وJSON وExcel. استخدم مجلد جديد أو افتح ملف الإعدادات للاستكمال.",
            )
        )
        self.description.setWordWrap(True)
        form.addRow(self.description)

    def update_fields(self):
        kind = "ABCD"[self.kind.currentIndex()]
        for key, widget in self.fields.items():
            widget.setEnabled(
                key
                in dict(
                    A="epsg target datum near",
                    B="areas services district population",
                    C="parcel",
                    D="epsg datum horizontal vertical near",
                )[kind].split()
            )
        self.normalize.setEnabled(kind == "A")
        self.sliver.setEnabled(kind == "C")
        self.repair.setEnabled(kind == "C")
        self.second.setEnabled(kind in "BD")

    def prepare(self):
        kind = "ABCD"[self.kind.currentIndex()]
        source = Path(self.source.text()).resolve()
        target = Path(self.output.text()).resolve()
        second = (
            Path(self.second.text()).resolve()
            if self.second.text() and kind in "BD"
            else None
        )
        if kind == "D" and (not second or second == source):
            raise ValueError("Select two surveys")
        if second and second.parent != source.parent:
            raise ValueError("Use the same input folder")
        name = self.saved.text()
        if (
            not self.output.text()
            or Path(name).name != name
            or not name.lower().endswith(".json")
            or not target.is_dir()
            or any(target.iterdir())
        ):
            raise ValueError("Choose a new JSON name and empty output")
        values = {}
        for key, w in self.fields.items():
            if w.isEnabled():
                value = w.text().strip()
                if not value:
                    raise ValueError("Check " + key)
                values[key] = (
                    int(value)
                    if key in ("epsg", "target")
                    else float(value)
                    if key in ("horizontal", "vertical", "near")
                    else value
                )
        doc = preset(
            kind,
            source.name,
            second.name if second else None,
            **values,
            language=self.editor.t("en", "ar"),
            project=self.name.text(),
            maps=self.maps.isChecked(),
            grid=self.grid.isChecked(),
            dpi=int(self.dpi.text()),
            extras=self.extras.isChecked(),
            organized=self.organized.isChecked(),
            layout=("map", "statistics", "table")[self.layout_type.currentIndex()],
            transform=("trim", "upper", "lower")[self.normalize.currentIndex()],
            sliver_area=float(self.sliver.text()) if kind == "C" else 0,
            spreadsheet=self.xlsx.isChecked(),
            repair=kind == "C" and self.repair.isChecked(),
        )
        plan(doc, Paths(source.parent, target), **self.editor.options)
        return doc, source.parent / name, target

    def accept(self):
        e = self.editor
        try:
            doc, path, output = self.prepare()
            save_workflow(doc, path, **e.options)
        except (ValueError, OSError) as exc:
            QMessageBox.warning(
                self,
                self.windowTitle(),
                e.t(
                    "Check settings, files and permissions",
                    "راجع الإعدادات والملفات والصلاحيات",
                )
                + " — "
                + (str(exc) if isinstance(exc, ValueError) else type(exc).__name__),
            )
            return
        e.editor.setPlainText(json.dumps(doc, ensure_ascii=False, indent=2))
        e.path = str(path)
        e.output = str(output)
        e.clear()
        e.recovery.setCurrentIndex(int(self.checkpoint.isChecked()))
        e.builder.fit()
        super().accept()
        e.start()
        e.monitor.show()
