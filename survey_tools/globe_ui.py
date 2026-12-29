"""Seven scrollable pages. The map and navigation remain visible during edits."""

from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLineEdit,
    QComboBox,
    QListWidget,
    QCheckBox,
    QScrollArea,
    QStackedWidget,
    QLabel,
    QSpinBox,
    QSplitter,
    QProgressBar,
    QPlainTextEdit,
    QAbstractItemView,
    QListView,
)
from qgis.gui import QgsProjectionSelectionWidget
from .globe_map import Preview, button
from .globe import GROUPS

STEPS = [
    ("Geographic selection", "الموقع الجغرافي"),
    ("Data sources", "مصادر البيانات"),
    ("Features & services", "المعالم والخدمات"),
    ("Coordinate system", "نظام الإحداثيات"),
    ("Quality & preview", "الجودة والمعاينة"),
    ("Processing settings", "إعدادات المعالجة"),
    ("Review & execute", "المراجعة والتنفيذ"),
]


def build(d):
    from . import globe_panels as panels

    t = d.t
    d.setWindowTitle(t("Global Atlas Generator", "مولد الأطلس العالمي"))
    d.setLayoutDirection(t(Qt.LeftToRight, Qt.RightToLeft))
    d.setObjectName("atlasStudio")
    d.setStyleSheet("""#atlasStudio QPushButton {padding:5px 9px; min-height:17px}
    #atlasStudio QLineEdit, #atlasStudio QComboBox, #atlasStudio QSpinBox {min-height:25px}
    #atlasStudio QLabel[section="true"] {font-weight:bold; margin-top:5px}
    #atlasStudio QPushButton[primary="true"] {background:#086658;color:white;border:1px solid #147a69;border-radius:4px;font-weight:bold}
    #atlasStudio QPushButton[primary="true"]:disabled {background:#536969}
    #atlasStudio QPushButton:focus {border:2px solid #20a897}
    """)
    root = QVBoxLayout(d)
    root.setSpacing(9)
    top = QHBoxLayout()
    root.addLayout(top)
    title = QLabel(d.windowTitle())
    font = title.font()
    font.setBold(True)
    font.setPointSize(14)
    title.setFont(font)
    top.addWidget(title, 1)
    d.offline = QCheckBox(t("Offline", "بدون إنترنت"))
    d.offline.setChecked(True)
    top.addWidget(d.offline)
    top.addWidget(button(t("Presets", "القوالب"), d.presets))
    top.addWidget(button(t("Help", "مساعدة"), d.help))
    d.nav = QComboBox()
    d.nav.addItems([f"{i + 1}   /   {t(*s)}" for i, s in enumerate(STEPS)])
    d.nav.setAccessibleName(t("Workflow stage", "مرحلة العمل"))
    root.addWidget(d.nav)
    split = QSplitter()
    root.addWidget(split, 1)
    d.stack = QStackedWidget()
    split.addWidget(d.stack)
    d.map = Preview(
        t,
        d.pick,
        lambda: d.message(t("Draw at least three vertices", "ارسم ثلاث نقط على الأقل")),
    )
    split.addWidget(d.map)
    split.setChildrenCollapsible(False)
    split.setSizes([420, 620])

    def page():
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setFrameShape(QScrollArea.NoFrame)
        pane = QWidget()
        sc.setWidget(pane)
        d.stack.addWidget(sc)
        box = QVBoxLayout(pane)
        box.setAlignment(Qt.AlignTop)
        box.setSpacing(7)
        return box

    def label(en, ar, section=False):
        w = QLabel(t(en, ar))
        w.setTextFormat(Qt.PlainText)
        w.setWordWrap(True)
        w.setProperty("section", section)
        box.addWidget(w)
        return w

    def line(*widgets):
        group = QHBoxLayout()
        for w in widgets:
            group.addWidget(w)
        box.addLayout(group)

    def combo(items):
        w = QComboBox()
        w.addItems(items)
        w.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        w.setMinimumContentsLength(6)
        return w

    def edit(en, ar):
        w = QLineEdit()
        w.setPlaceholderText(t(en, ar))
        w.setAccessibleName(t(en, ar))
        w.setClearButtonEnabled(True)
        return w

    def action(en, ar, fn):
        return button(t(en, ar), fn)

    def check(en, ar):
        return QCheckBox(t(en, ar))

    def spin(en, ar, lo, hi, val):
        w = QSpinBox()
        w.setRange(lo, hi)
        w.setValue(val)
        w.setAccessibleName(t(en, ar))
        line(QLabel(t(en, ar)), w)
        return w

    box = page()
    label("01   /   Countries & territories", "٠١   /   الدول والأقاليم", True)
    d.search = edit("Country, code or local name", "الدولة أو الكود أو الاسم المحلي")
    d.world = action("Load catalog", "تحميل الفهرس", d.load_world)
    line(d.search, d.world)
    box.addWidget(action("Coverage and ID changes", "التغطية وتغييرات الأكواد",
                         lambda: panels.country_report(d)))
    d.continent = combo([])
    d.subregion = combo([])
    d.scope = combo(t(["All", "Recent", "Favorites"], ["الكل", "الأخيرة", "المفضلة"]))
    line(d.continent, d.subregion, d.scope)
    d.country = combo([])
    line(
        d.country,
        action("★", "★", lambda: d.favorite("country", d.country.currentData())),
    )
    d.availability = label(
        "Load the cached catalog or disable Offline to connect.",
        "حمّل الفهرس المحفوظ أو ألغِ وضع عدم الاتصال للاتصال بالمصدر.",
    )
    label("02   /   Boundaries", "٠٢   /   الحدود", True)
    d.provider = combo(
        ["geoBoundaries", "Natural Earth", "HDX", t("Local polygons", "حدود محلية")]
    )
    d.level = combo([])
    d.fetch = action("Load", "تحميل", d.load_regions)
    line(d.provider, d.level, d.fetch)
    line(
        action("Keep edition", "حفظ المرجع", lambda: panels.remember(d)),
        action("Compare", "مقارنة", lambda: panels.difference(d)),
    )
    from qgis.PyQt.QtWidgets import QDoubleSpinBox
    d.compare_share = spin("Min. overlap each way (%)", "أقل تداخل في الاتجاهين (%)", 0, 100, 95)
    d.compare_delta = QDoubleSpinBox()
    d.compare_delta.setDecimals(6)
    d.compare_delta.setRange(0, 1e9)
    d.compare_delta.setValue(1)
    caption = t("Max. area difference (km²)", "أقصى فرق مساحة (كم²)")
    d.compare_delta.setAccessibleName(caption)
    line(QLabel(caption), d.compare_delta)
    box.addWidget(action("Review parent link", "مراجعة التبعية", lambda: panels.review_parent(d)))
    d.min_share = spin("Min. spatial share (%)", "أقل نسبة تداخل (%)", 0, 100, 0)
    d.crumb = label("No parent filter", "بدون تصفية بالأصل")
    d.filter = edit("Name, alias, ID or city", "اسم أو كود أو مدينة")
    line(
        action(
            "Search loaded levels", "بحث في المستويات المحملة", lambda: panels.search(d)
        ),
        action("Search cache", "بحث في الكاش", lambda: panels.cached_search(d)),
    )
    line(
        action("Clear search index", "مسح فهرس البحث", lambda: panels.clear_search(d)),
    )
    line(
        d.filter, action("Parent ↓", "تفرع ↓", d.parent_filter), action("↑", "↑", d.up)
    )
    d.regions = QListView()
    d.regions.setSelectionMode(QAbstractItemView.ExtendedSelection)
    d.regions.setUniformItemSizes(True)
    d.regions.setMinimumHeight(110)
    box.addWidget(d.regions, 1)
    line(
        action("All", "الكل", d.regions.selectAll),
        action("None", "إلغاء", d.regions.clearSelection),
        action("Invert", "عكس", d.invert),
        action("IDs", "أكواد", d.ids),
    )
    d.add = action("Add to study area", "إضافة لنطاق الدراسة", d.include)
    d.add.setProperty("primary", True)
    line(
        d.add,
        action("Undo", "تراجع", lambda: d.undo(-1)),
        action("Redo", "إعادة", lambda: d.undo(1)),
    )
    d.basket = QListWidget()
    d.basket.setMaximumHeight(84)
    d.basket.setSelectionMode(QAbstractItemView.ExtendedSelection)
    box.addWidget(d.basket)
    line(
        action("Remove", "حذف", d.remove),
        action("Clear", "مسح", lambda: d.set_rows([])),
        action("★ Region", "★ منطقة", d.star_region),
    )
    d.dissolve = check("Dissolve into one area", "دمج الحدود في نطاق واحد")
    box.addWidget(d.dissolve)
    label("03   /   Direct selection", "٠٣   /   التحديد المباشر", True)
    d.custom = check("Use shape directly as coverage", "استخدم الرسم نفسه كنطاق")
    box.addWidget(d.custom)
    d.predicate = combo(
        t(
            ["Intersects", "Within", "Contains", "Touches"],
            ["يتقاطع", "داخل", "يحتوي", "يلامس"],
        )
    )
    line(
        d.predicate,
        action("Map extent", "مدى الخريطة", d.by_extent),
        action("Coordinates", "إحداثيات", d.coordinates),
    )
    line(
        action("Project polygons", "مضلعات المشروع", d.project),
        action("Search cities", "بحث المدن", d.cities),
    )
    box = page()
    label("Feature provider", "مصدر المعالم", True)
    d.source = combo(
        [
            t("Boundaries only", "الحدود فقط"),
            "Natural Earth · " + t("Features", "المعالم"),
            "Natural Earth · " + t("Places", "المدن"),
            t("Local vector", "متجه محلي"),
            "OSM · PBF/XML",
            "OSM · Geofabrik",
            "OSM · Overpass",
            "Copernicus DEM",
            "ESA WorldCover",
            "WorldPop",
            "HydroBASINS",
            "WorldClim · " + t("local", "محلي"),
            "HydroSHEDS · " + t("local", "محلي"),
        ]
    )
    box.addWidget(d.source)
    line(
        action("Prefer source", "تفضيل المصدر", d.prefer),
        action("Source status", "حالة المصادر", d.status_panel),
    )
    d.details = label("", "")
    d.local = edit("Local dataset", "ملف محلي")
    d.region = edit("Region ID or basin code", "معرف المنطقة أو الحوض")
    line(d.local, action("Browse", "اختيار", d.browse))
    box.addWidget(d.region)
    d.fallback = combo(
        t(
            ["No fallback", "Validated cache", "Geofabrik", "Validated cache → Geofabrik"],
            ["بدون بديل", "الذاكرة الموثقة", "Geofabrik", "الكاش الموثق ثم Geofabrik"],
        )
    )
    line(QLabel(t("On outage", "عند الانقطاع")), d.fallback)
    d.year = spin("WorldPop year", "سنة السكان", 2000, 2020, 2020)
    d.lookup_years = action("Discover country years", "عرض السنوات المتاحة للدولة", d.find_years)
    box.addWidget(d.lookup_years)
    d.member = edit("HydroBASINS .shp member", "ملف shp داخل الأرشيف")
    box.addWidget(d.member)
    d.terms = check("I accept HydroBASINS terms", "أوافق على ترخيص الأحواض")
    box.addWidget(d.terms)
    for k, en, ar in [
        ("variable", "Climate variable", "المتغير المناخي"),
        ("units", "Units", "الوحدات"),
        ("period", "Period", "الفترة"),
    ]:
        w = edit(en, ar)
        setattr(d, k, w)
        box.addWidget(w)
    box = page()
    d.cat_search = edit("Search categories", "بحث الفئات")
    d.group = combo(
        [t(*g[:2]) for g in GROUPS]
        + [t("Education + health", "الصحة والتعليم"), t("Favorites", "المفضلة")]
    )
    line(d.group, action("Apply preset", "تطبيق", d.apply_group))
    box.addWidget(d.cat_search)
    d.categories = QListWidget()
    d.categories.setMinimumHeight(200)
    box.addWidget(d.categories, 1)
    line(
        action("Clear", "مسح", d.clear_categories),
        action("★ Favorite", "★ مفضلة", d.star_category),
    )
    d.geometry = combo(
        t(
            ["All geometry families", "Points / OSM sites", "Lines", "Polygons"],
            ["كل الأشكال", "نقاط أو مواقع", "خطوط", "مضلعات"],
        )
    )
    box.addWidget(d.geometry)
    d.field = edit("Attribute", "الحقل")
    d.value = edit("Equals", "يساوي")
    line(d.field, d.value)
    box.addWidget(action("Compound filter…", "شروط مركبة…", lambda: panels.discover(d)))
    d.duplicates = check("Review duplicate candidates", "مراجعة التكرار")
    box.addWidget(d.duplicates)
    label(
        "OSM coverage varies. A zero count only describes these data.",
        "تغطية OSM متفاوتة. الصفر يخص البيانات دي بس.",
    )
    box = page()
    label("Output CRS", "نظام الإحداثيات الناتج", True)
    d.operation = combo(
        t(
            [
                "Local distance",
                "Area / density",
                "Global display",
                "National / continental area",
            ],
            ["مسافات محلية", "مساحة أو كثافة", "عرض عالمي", "مساحة دولة أو قارة"],
        )
    )
    box.addWidget(d.operation)
    d.crs = QgsProjectionSelectionWidget()
    d.crs.setCrs(crs(4326))
    box.addWidget(d.crs)
    line(
        action("Recommend", "ترشيح", d.recommend),
        action("Project", "المشروع", d.project_crs),
        action("WGS 84", "WGS 84", lambda: d.crs.setCrs(crs(4326))),
    )
    line(
        action(
            "★ EPSG", "★ EPSG", lambda: d.favorite("references", d.crs.crs().authid())
        ),
        action("Saved CRS", "نظم محفوظة", d.select_crs),
        action("Original CRS", "نظام الملف", d.original_crs),
    )
    box.addWidget(action("Point height · EGM96", "ارتفاع نقطة · EGM96", lambda: panels.height_tool(d)))
    d.crsinfo = label("", "")
    label(
        "Horizontal coordinates only. No height adjustment. Degrees cannot be used as planar metres.",
        "تحويل أفقي فقط. الارتفاعات ثابتة. الدرجات لا تصلح كأمتار مستوية.",
    )
    box = page()
    d.audit = QPlainTextEdit()
    d.audit.setReadOnly(True)
    box.addWidget(d.audit, 1)
    line(
        action("Check coverage", "فحص النطاق", d.audit_regions),
        action("Fit", "توسيط", d.map.fit),
    )
    box = page()
    d.profile = combo(
        t(
            ["Low memory", "Balanced", "High performance", "Custom"],
            ["ذاكرة قليلة", "متوازن", "أداء عالٍ", "مخصص"],
        )
    )
    box.addWidget(d.profile)
    d.memory_mb = spin("Buffers (MiB)", "المخازن (MiB)", 8, 1024, 32)
    d.chunk = spin("Chunk", "الدفعة", 1, 16384, 256)
    d.preview = spin("Preview features", "حد المعاينة", 1, 50000, 500)
    label(
        "One active job. Native layers and renderers use additional memory.",
        "مهمة واحدة. طبقات البرنامج والرسم بتستخدم ذاكرة إضافية.",
    )
    d.download_mb = spin("Download limit (MiB)", "حد التنزيل (MiB)", 1, 4096, 256)
    d.max_mb = spin("Cache (MiB)", "التخزين (MiB)", 1, 65536, 1024)
    d.max_stale_days = spin("Allow expired cache (extra days, 0 = never)", "السماح بعد انتهاء الصلاحية (أيام إضافية، صفر للرفض)", 0, 3650, 0)
    d.days = spin("Expiry (days)", "الصلاحية بالأيام", 1, 3650, 30)
    d.limit_history = spin(
        "Recent items", "عدد العناصر الأخيرة", 1, 100, d.settings("limit", 15)
    )
    d.limit_history.valueChanged.connect(lambda value: d.put("limit", value))
    d.refresh = check("Refresh on next request", "تحديث في الطلب التالي")
    box.addWidget(d.refresh)
    line(
        action("Cache manager", "إدارة التخزين", d.cache_manager),
        action("Defaults", "الافتراضي", d.defaults),
    )
    box = page()
    d.partition = combo(
        t(
            [
                "Together",
                "Per country",
                "Per level",
                "Per region",
                "Per category · reference / local OSM",
            ],
            [
                "معًا",
                "لكل دولة",
                "لكل مستوى",
                "لكل منطقة",
                "لكل فئة · مرجعي أو OSM محلي",
            ],
        )
    )
    box.addWidget(d.partition)
    d.partition.currentIndexChanged.connect(
        lambda *_: d.review.setPlainText(d.summary())
    )
    d.output = edit("New output folder", "مجلد نتائج جديد")
    line(d.output, action("Browse", "اختيار", d.destination))
    d.atlas = check("Generate point atlas PDF", "إنشاء أطلس نقاط PDF")
    d.load = check("Load final layers into project", "إضافة الطبقات للمشروع")
    box.addWidget(d.atlas)
    box.addWidget(d.load)
    d.review = QPlainTextEdit()
    d.review.setReadOnly(True)
    box.addWidget(d.review, 1)
    d.start = action("Prepare Atlas Data", "تجهيز بيانات الأطلس", d.execute)
    d.start.setProperty("primary", True)
    box.addWidget(d.start)
    line(
        action("Retry", "إعادة المحاولة", d.retry),
        action("Export log", "تصدير السجل", d.export),
    )
    box.addWidget(
        action("Retry failed groups", "إعادة المجموعات الفاشلة", d.failed_groups)
    )
    box.addWidget(action("Resume interrupted groups", "استكمال المجموعات المتوقفة",
                         lambda: d.execute(resume=True)))
    d.info = QLabel()
    d.info.setTextFormat(Qt.PlainText)
    d.info.setWordWrap(True)
    root.addWidget(d.info)
    d.progress = QProgressBar()
    root.addWidget(d.progress)
    nav = QHBoxLayout()
    root.addLayout(nav)
    d.count = QLabel()
    nav.addWidget(d.count, 1)
    d.pause = action("Pause", "إيقاف مؤقت", d.pause_job)
    d.stop = action("Cancel", "إلغاء", d.cancel)
    d.prev = action(
        "Previous", "السابق", lambda: d.nav.setCurrentIndex(d.nav.currentIndex() - 1)
    )
    d.next = action(
        "Next", "التالي", lambda: d.nav.setCurrentIndex(d.nav.currentIndex() + 1)
    )
    for w in [d.pause, d.stop, d.prev, d.next]:
        nav.addWidget(w)
    d.resize(1090, 700)
    d.provider.setMinimumContentsLength(13)
    d.level.setMinimumContentsLength(10)
    d.country.currentTextChanged.connect(d.country.setToolTip)
    d.level.currentTextChanged.connect(d.level.setToolTip)


from .geo_import import crs
