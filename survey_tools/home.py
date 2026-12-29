"""Native tool navigator. Store only bounded tool IDs and outcome codes on opt-in."""

import json
from qgis.PyQt.QtCore import Qt, QSettings, QSize
from qgis.PyQt.QtGui import QIcon, QPixmap, QPainter, QColor, QPen, QKeySequence
from qgis.PyQt.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QComboBox,
    QListWidget,
    QListWidgetItem,
    QLabel,
    QLineEdit,
    QPushButton,
    QCheckBox,
    QShortcut,
    QSplitter,
    QWidget,
    QMessageBox,
)

KEY = "SurveyTools/home/"
GROUPS = [
    ("Home", "الرئيسية"),
    ("Survey tools", "المساحة"),
    ("Coordinate tools", "الإحداثيات"),
    ("Data validation", "فحص البيانات"),
    ("Spatial analysis", "التحليل المكاني"),
    ("Automation", "الأتمتة"),
    ("Favorites", "المفضلة"),
    ("Recent", "المستخدمة مؤخرًا"),
    ("Execution history", "سجل التنفيذ"),
    ("Settings", "الإعدادات"),
    ("Help and documentation", "المساعدة والدليل"),
]
EXTRA = [
    ("Workflow builder", "الباني المرئي"),
    ("Batch processing", "المعالجة بالدفعات"),
    ("Atlas generator", "إنشاء الأطلس"),
    ("Reports", "التقارير"),
]
HINTS = [
    (
        "Drag operations onto the canvas. Save as JSON before running.",
        "اسحب العمليات للوحة واحفظ ملف JSON قبل التشغيل.",
    ),
    (
        "Open a workflow with $input and select files or a folder.",
        "افتح سير عمل فيه ‎$input واختر ملفات أو مجلدًا.",
    ),
    (
        "Use polygons and service points on one projected metre grid.",
        "اختر مضلعات ونقط خدمات بنفس النظام المسقط بالمتر.",
    ),
    (
        "In the builder, add a report operation and select an unused directory.",
        "أضف عملية تقرير في الباني واختر مجلدًا جديدًا غير مستخدم.",
    ),
]


LEGACY = tuple("import_xy export_xy reproject measure count_layers pdf inspect resection dem repeat traverse "
               "stations segments corners stake locate grades services indicators workflow batch atlas reports".split())


def stable(value):
    if type(value) is int and 0 <= value < len(LEGACY):
        return LEGACY[value]
    return value


def load(key):
    try:
        result = json.loads(QSettings().value(KEY + key, "[]"))
        if not isinstance(result, list):
            return []
        if key == "history":
            return [[stable(r[0]), r[1]] for r in result if isinstance(r, list) and len(r) == 2]
        return [stable(i) for i in result] if key in ("stars", "recent") else result
    except (ValueError, TypeError):
        return []


def remember(index, status):
    settings = QSettings()
    if not settings.value(KEY + "enabled", False, type=bool):
        return
    index = stable(index)
    recent = [index] + [i for i in load("recent") if i != index]
    settings.setValue(KEY + "recent", json.dumps(recent[:8]))
    if status:
        settings.setValue(
            KEY + "history", json.dumps(([[index, status]] + load("history"))[:30])
        )


def marker(kind):
    pix = QPixmap(64, 64)
    pix.fill(Qt.transparent)
    pix.setDevicePixelRatio(2)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    color = QColor(("#137c78", "#346fa4", "#97612d", "#86559c", "#367c4d")[kind % 5])
    p.setPen(QPen(color, 2))
    p.setBrush(color.lighter(180))
    p.drawRoundedRect(2, 2, 28, 28, 7, 7)
    p.drawLine(7, 23, 15, 8 + kind % 6)
    p.drawLine(15, 8 + kind % 6, 25, 20)
    p.setBrush(color)
    for x, y in [(7, 23), (15, 8 + kind % 6), (25, 20)]:
        p.drawEllipse(x - 2, y - 2, 4, 4)
    p.end()
    return QIcon(pix)


class Home(QDialog):
    def __init__(self, plugin):
        from .plugin import SurveyDialog

        super().__init__(plugin.iface.mainWindow())
        self.plugin = plugin
        self.resize(820, 570)
        self.setWindowTitle(plugin.menu)
        self.tools = SurveyDialog(plugin.iface)
        self.tools.setParent(self, Qt.Dialog)
        self.names = {**self.tools.registry, **dict(zip(("workflow","batch","atlas","reports"), EXTRA, strict=True))}
        self.groups = dict(zip(LEGACY, [
            2,
            2,
            2,
            4,
            4,
            4,
            3,
            1,
            3,
            1,
            1,
            1,
            1,
            1,
            1,
            1,
            1,
            4,
            4,
            5,
            5,
            5,
            5,
        ], strict=True))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        top = QHBoxLayout()
        layout.addLayout(top)
        title = QLabel("GEOMATICS   /   Survey Tools")
        font = title.font()
        font.setBold(True)
        font.setPointSize(14)
        title.setFont(font)
        top.addWidget(title, 1)
        self.lang = QComboBox()
        self.lang.addItems(["العربية", "English"])
        self.lang.setCurrentIndex(self.tools.language.currentIndex())
        self.world = QPushButton()
        self.world.clicked.connect(lambda: plugin.global_atlas())
        top.addWidget(self.world)
        self.health = QPushButton()
        self.health.clicked.connect(self.show_health)
        top.addWidget(self.health)
        top.addWidget(self.lang)
        split = QSplitter()
        self.nav = QListWidget()
        self.nav.setSpacing(4)
        split.addWidget(self.nav)
        pane = QWidget()
        body = QVBoxLayout(pane)
        self.query = QLineEdit()
        self.query.setClearButtonEnabled(True)
        self.list = QListWidget()
        self.list.setIconSize(QSize(30, 30))
        self.list.setSpacing(3)
        self.detail = QLabel()
        self.detail.setWordWrap(True)
        self.detail.setMinimumHeight(60)
        self.opt = QCheckBox()
        self.opt.setChecked(QSettings().value(KEY + "enabled", False, type=bool))
        self.clear = QPushButton()
        for widget in (self.query, self.list, self.detail, self.opt, self.clear):
            body.addWidget(widget)
        buttons = QHBoxLayout()
        self.star = QPushButton()
        self.open = QPushButton()
        self.open.setDefault(True)
        for widget in (self.star, self.open):
            buttons.addWidget(widget)
        body.addLayout(buttons)
        split.addWidget(pane)
        split.setSizes([220, 560])
        layout.addWidget(split)
        self.lang.currentIndexChanged.connect(self.translate)
        self.nav.currentRowChanged.connect(self.refresh)
        self.query.textChanged.connect(self.refresh)
        self.list.currentRowChanged.connect(self.describe)
        self.list.itemDoubleClicked.connect(self.launch)
        self.open.clicked.connect(self.launch)
        self.star.clicked.connect(self.toggle)
        self.opt.toggled.connect(lambda on: QSettings().setValue(KEY + "enabled", on))
        self.clear.clicked.connect(self.erase)
        QShortcut(QKeySequence.Find, self, activated=self.query.setFocus)
        self.translate()

    def t(self, en, ar):
        return en if self.lang.currentIndex() else ar

    def show_health(self):
        panel = self.plugin.health
        panel.refresh()
        panel.show()
        panel.raise_()

    def translate(self):
        self.setLayoutDirection(self.t(Qt.LeftToRight, Qt.RightToLeft))
        self.tools.language.setCurrentIndex(self.lang.currentIndex())
        self.world.setText(self.t("Global Atlas Generator", "مولد الأطلس العالمي"))
        self.health.setText(self.t("Source health", "حالة المصادر"))
        self.nav.clear()
        self.nav.addItems([self.t(*g) for g in GROUPS])
        self.query.setPlaceholderText(
            self.t("Search tools    Ctrl+F", "ابحث في الأدوات    Ctrl+F")
        )
        self.nav.setAccessibleName(self.t("Categories", "الأقسام"))
        self.list.setAccessibleName(self.t("Tool list", "قائمة الأدوات"))
        self.lang.setAccessibleName(self.t("Language", "اللغة"))
        self.query.setAccessibleName(self.query.placeholderText())
        self.opt.setText(
            self.t(
                "Remember recent tools and results on this device",
                "حفظ الأدوات الأخيرة وحالة التنفيذ على الجهاز",
            )
        )
        self.clear.setText(
            self.t("Clear history and recent tools", "مسح السجل والأدوات الأخيرة")
        )
        self.open.setText(self.t("Open tool", "فتح الأداة"))
        self.nav.setCurrentRow(0)

    def erase(self):
        for key in ("recent", "history", "monitor"):
            QSettings().remove(KEY + key)
        self.refresh()

    def refresh(self):
        group = self.nav.currentRow()
        self.list.clear()
        for w in (self.opt, self.clear):
            w.setVisible(group == 9)
        for w in (self.star, self.open, self.query, self.list):
            w.setVisible(group < 9)
        if group == 10:
            self.detail.setText(
                self.t(
                    "Select a category or search by name. Use new output folders. Guides and examples: ",
                    "اختر القسم أو ابحث بالاسم. استخدم مجلدات جديدة للنتائج. الدليل والأمثلة ",
                )
                + '<a href="https://github.com/mhnd7-ai/Geomatics-Toolkit/blob/main/USAGE.md">USAGE.md</a>'
            )
            self.detail.setOpenExternalLinks(True)
            return
        self.detail.setText("")
        if group == 9:
            return
        ids = (
            load({6: "stars", 7: "recent", 8: "history"}[group])
            if group >= 6
            else self.names
        )
        for i in ids:
            status = ""
            if group == 8:
                if not isinstance(i, list) or len(i) != 2:
                    continue
                i, status = i
            if not isinstance(i, str) or i not in self.names:
                continue
            category = self.groups.get(i, 1)
            if 0 < group < 6 and category != group:
                continue
            if self.query.text().casefold() not in " ".join(self.names[i]).casefold():
                continue
            name = self.t(*self.names[i])
            item = QListWidgetItem(
                marker(category), name + ("   ·   " + str(status) if status else "")
            )
            item.setData(Qt.UserRole, i)
            self.list.addItem(item)
        self.list.setCurrentRow(0)
        self.describe()

    def index(self):
        """Compatibility for callers using the original 23 positions."""
        key = self.action_id()
        return LEGACY.index(key) if key in LEGACY else None

    def action_id(self):
        item = self.list.currentItem()
        return item.data(Qt.UserRole) if item else None

    def describe(self):
        i = self.action_id()
        for w in (self.open, self.star):
            w.setEnabled(i is not None)
        self.star.setText(
            self.t("★ Remove favorite", "★ إزالة من المفضلة")
            if i in load("stars")
            else self.t("☆ Favorite", "☆ إضافة للمفضلة")
        )
        if i is None:
            self.detail.setText(
                self.t(
                    "No matches. Check search or history settings.",
                    "لا توجد نتائج. راجع البحث أو إعدادات السجل.",
                )
            )
        elif i in self.tools.registry:
            self.tools.task.setCurrentIndex(self.tools.task.findData(i))
            self.detail.setText(self.tools.hint.text())
        else:
            self.detail.setText(self.t(*HINTS[("workflow","batch","atlas","reports").index(i)]))

    def toggle(self):
        stars = load("stars")
        i = self.action_id()
        if i in stars:
            stars.remove(i)
        else:
            stars.append(i)
        QSettings().setValue(KEY + "stars", json.dumps(stars))
        if self.nav.currentRow() == 6:
            self.refresh()
        else:
            self.describe()

    def launch(self):
        i = self.action_id()
        if i is None:
            return
        remember(i, None)
        if i in self.tools.registry:
            self.tools.report.clear()
            self.tools.exec_()
        elif i == "atlas":
            import processing

            try:
                processing.execAlgorithmDialog("surveytools:atlas", {})
            except Exception:
                QMessageBox.warning(
                    self,
                    self.windowTitle(),
                    self.t("Cannot open Processing", "تعذر فتح المعالجة"),
                )
        else:
            self.plugin.open_workflow()
            editor = self.plugin.editor
            editor.language.setCurrentIndex(1 - self.lang.currentIndex())
            editor.tabs.setCurrentIndex(0)
            editor.builder.search.setText("report" if i == "reports" else "")
