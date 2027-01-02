from pathlib import Path

import processing
from qgis.PyQt.QtGui import QIcon
from qgis.PyQt.QtCore import Qt, QSettings
from qgis.PyQt.QtWidgets import (
    QAction, QComboBox, QDialog, QFileDialog, QFormLayout, QLabel,
    QPlainTextEdit, QPushButton, QVBoxLayout,
)
from qgis.core import Qgis, QgsApplication, QgsProject, QgsVectorLayer
from qgis.gui import QgsMapLayerComboBox, QgsProjectionSelectionDialog

from qgis.core import QgsFieldProxyModel
from qgis.gui import QgsFieldComboBox

from .service_workflow import SurveyProvider
from .community import COMMUNITY, count_services, indicators
from .field_tools import dem_dialog, resection_dialog
from .field_geometry import FIELD_ACTIONS, run_field_tool
from .survey_dialogs import compare_dialog, traverse_dialog
from .operations import export_pdf, export_points, import_points, inspect, measure


def atlas_icon(resource="/mActionZoomFullExtent.svg"):
    icon = QgsApplication.getThemeIcon(resource)
    return QIcon(str(Path(__file__).with_name("icon.png"))) if icon.isNull() else icon


def feature_count(layer):
    count = layer.featureCount()
    return count if count >= 0 else sum(1 for _ in layer.getFeatures())


class SurveyTools:
    menu = "Survey Tools | أدوات المساحة"

    def __init__(self, iface):
        self.iface = iface

    def initProcessing(self):
        if not hasattr(self, "provider"):
            registry = QgsApplication.processingRegistry()
            existing = registry.providerById("surveytools")
            if existing is not None:
                # Python classes may have been reimported during plugin reload.
                if not (getattr(existing, "retiring", False)
                        and isinstance(getattr(existing, "_survey_leases", None), set)):
                    raise RuntimeError("Processing provider surveytools already registered")
                existing.retiring = False
                self.provider = existing
            else:
                provider = SurveyProvider()
                provider._survey_leases = set()
                if not registry.addProvider(provider):
                    raise RuntimeError("Could not register Processing provider surveytools")
                self.provider = provider

    def initGui(self):
        if hasattr(self, "action"):
            return
        self.initProcessing()
        from .health_panel import HealthPanel
        self.health = HealthPanel(self.iface.mainWindow())
        self.action = QAction(self.menu, self.iface.mainWindow())
        self.action.triggered.connect(self.open)
        self.iface.addPluginToMenu(self.menu, self.action)
        self.automation = QAction("Automation | الأتمتة", self.iface.mainWindow())
        self.automation.triggered.connect(self.open_workflow)
        self.iface.addPluginToMenu(self.menu, self.automation)

        self.navigator = QAction("Home | الرئيسية", self.iface.mainWindow())
        self.navigator.triggered.connect(self.home)
        self.iface.addPluginToMenu(self.menu, self.navigator)

        icon = atlas_icon()
        self.globe_action = QAction(
            icon,
            "Global Atlas Generator | مولد الأطلس العالمي",
            self.iface.mainWindow(),
        )
        self.globe_action.triggered.connect(self.global_atlas)
        self.iface.addPluginToMenu(self.menu, self.globe_action)
        if hasattr(self.iface, "addToolBarIcon"):
            self.iface.addToolBarIcon(self.globe_action)

    def global_atlas(self):
        from .globe_window import Dialog

        if not hasattr(self, "studio"):
            self.studio = Dialog(self.iface.mainWindow())
        self.studio.show()
        self.studio.raise_()

    def home(self):
        from .home import Home
        if not hasattr(self, "hub"):
            self.hub = Home(self)
        self.hub.refresh()
        self.hub.show()
        self.hub.raise_()

    def open_workflow(self):
        from .workflow_dialog import WorkflowDialog
        if not hasattr(self, "editor"):
            self.editor = WorkflowDialog(self.iface.mainWindow())
        self.editor.show()
        self.editor.raise_()

    def unload(self):
        if hasattr(self,"health"):
            self.health.unload()
            del self.health
        if hasattr(self, "studio"):
            self.studio.unload()
            del self.studio
        for name, callback in (("globe_action", self.global_atlas), ("action", self.open),
                               ("navigator", self.home), ("automation", self.open_workflow)):
            action = self.__dict__.pop(name, None)
            if action is None:
                continue
            action.triggered.disconnect(callback)
            self.iface.removePluginMenu(self.menu, action)
            if name == "globe_action" and hasattr(self.iface, "removeToolBarIcon"):
                self.iface.removeToolBarIcon(action)
            action.deleteLater()
        if hasattr(self, "hub"):
            self.hub.hide()
            self.hub.deleteLater()
            del self.hub
        release = self._provider_release()
        if hasattr(self, "editor"):
            self.editor.unload(release)
            del self.editor
        else:
            release()

    def _provider_release(self):
        """Keep the provider until every retiring editor has released its runner."""
        provider = self.__dict__.pop("provider", None)
        lease = object()
        if provider is not None:
            provider.retiring = True
            provider._survey_leases.add(lease)

        def release():
            if provider is None or lease not in provider._survey_leases:
                return
            provider._survey_leases.remove(lease)
            if provider.retiring and not provider._survey_leases:
                provider.retiring = False
                registry = QgsApplication.processingRegistry()
                if registry is not None and registry.providerById("surveytools") is provider:
                    registry.removeProvider(provider)

        return release

    def open(self):
        dialog = SurveyDialog(self.iface)
        dialog.exec_()
        dialog.deleteLater()


class SurveyDialog(QDialog):
    field_ids = tuple(FIELD_ACTIONS)
    community_ids = tuple(COMMUNITY)
    registry = {
        "import_xy": ("Import CSV points", "استيراد نقاط CSV"),
        "export_xy": ("Export XY points to CSV", "تصدير إحداثيات النقاط إلى CSV"),
        "reproject": ("Transform layer coordinates", "تحويل إحداثيات الطبقة"),
        "measure": ("Measure length or area", "حساب الأطوال أو المساحات"),
        "count_layers": ("Count features by layer", "حصر المعالم حسب الطبقة"),
        "pdf": ("Export current map to PDF", "تصدير الخريطة الحالية إلى PDF"),
        "inspect": ("Check survey data", "فحص البيانات المساحية"),
        "resection": ("Three-point resection", "التقاطع العكسي بثلاث نقاط"),
        "dem": ("Compare two DEMs", "مقارنة نموذجي ارتفاعات"),
        "repeat": ("Compare repeat surveys", "مقارنة رفعتين مساحيتين"),
        "traverse": ("Adjust closed traverse", "ضبط الترافيرس المغلق"),
        **{key: tool[0] for key, tool in FIELD_ACTIONS.items()},
        **COMMUNITY,
    }
    actions = list(registry.values())

    def __init__(self, iface):
        super().__init__(iface.mainWindow())
        self.iface = iface
        self.setWindowTitle(SurveyTools.menu)
        self.resize(520, 390)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        layout.addLayout(form)
        self.language = QComboBox()
        self.language.addItems(["العربية", "English"])
        self.language.setCurrentIndex(int(QSettings().value("SurveyTools/language", 0)))
        form.addRow("اللغة / Language", self.language)
        self.task = QComboBox()
        self.task_label = QLabel()
        form.addRow(self.task_label, self.task)
        self.layer = QgsMapLayerComboBox()
        self.layer.setFilters(Qgis.LayerFilter.VectorLayer)
        if isinstance(iface.activeLayer(), QgsVectorLayer):
            self.layer.setLayer(iface.activeLayer())
        self.layer_label = QLabel()
        form.addRow(self.layer_label, self.layer)
        self.services = QgsMapLayerComboBox()
        self.services.setFilters(Qgis.LayerFilter.PointLayer)
        self.population = QgsFieldComboBox()
        self.count = QgsFieldComboBox()
        for picker in (self.population, self.count):
            picker.setFilters(QgsFieldProxyModel.Numeric)
        self.extra_rows = []
        for picker in (self.services, self.population, self.count):
            label = QLabel()
            form.addRow(label, picker)
            self.extra_rows.append((label, picker))
        self.layer.layerChanged.connect(self.update_fields)
        self.update_fields(self.layer.currentLayer())
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        layout.addWidget(self.hint)
        self.button = QPushButton()
        layout.addWidget(self.button)
        self.report = QPlainTextEdit()
        self.report.setReadOnly(True)
        layout.addWidget(self.report)
        self.language.currentIndexChanged.connect(self.translate)
        self.task.currentIndexChanged.connect(self.update_controls)
        self.button.clicked.connect(self.run)
        self.translate()

    def t(self, english, arabic):
        return arabic if self.language.currentIndex() == 0 else english

    def translate(self):
        QSettings().setValue("SurveyTools/language", self.language.currentIndex())
        self.setLayoutDirection(self.t(Qt.LeftToRight, Qt.RightToLeft))
        key = self.task.currentData() or "import_xy"
        self.task.blockSignals(True)
        self.task.clear()
        for action, pair in self.registry.items():
            self.task.addItem(self.t(*pair), action)
        self.task.setCurrentIndex(self.task.findData(key))
        self.task.blockSignals(False)
        self.task_label.setText(self.t("Tool", "الأداة"))
        self.layer_label.setText(self.t("Layer", "الطبقة"))
        self.button.setText(self.t("Run", "تنفيذ"))
        self.update_controls()

    def update_fields(self, layer):
        for picker in (self.population, self.count):
            picker.setLayer(layer)
        if layer and layer.fields().indexFromName("service_count") >= 0:
            self.count.setField("service_count")
        if layer and layer.fields().indexFromName("population") >= 0:
            self.population.setField("population")

    def update_controls(self):
        key = self.task.currentData()
        self.layer.setEnabled(key in ("export_xy", "reproject", "measure", "inspect", *self.field_ids, *self.community_ids))
        self.layer_label.setText(self.t("Layer", "الطبقة"))
        hints = {
            "import_xy": ("UTF-8 CSV with id,x,y. Choose the source CRS. Imported points form a temporary layer.", "ملف CSV بترميز UTF-8 وأعمدة id,x,y. اختر نظام إحداثيات المصدر. تُضاف النقاط إلى طبقة مؤقتة."),
            "export_xy": ("Writes id,x,y in the layer CRS. Only XY coordinates are exported.", "يكتب الأعمدة id,x,y بنظام الطبقة ويصدّر الإحداثيات الأفقية فقط."),
            "reproject": ("Creates a temporary layer in the target CRS.", "ينشئ طبقة مؤقتة بنظام الإحداثيات المستهدف."),
            "measure": ("WGS84 ellipsoidal length in metres or area in square metres for every feature.", "قياسات إهليلجية على WGS84 لكل معلم، بالمتر للأطوال وبالمتر المربع للمساحات."),
            "count_layers": ("Counts all features in each vector layer in the project.", "يحسب عدد المعالم في كل طبقة متجهة بالمشروع."),
            "pdf": ("Exports visible map layers at the current view.", "يصدّر الطبقات الظاهرة ضمن نطاق العرض الحالي."),
            "inspect": ("Checks the CRS, empty or invalid geometries, and coincident XY points.", "يفحص نظام الإحداثيات والهندسات الفارغة وغير الصالحة والنقاط المتطابقة أفقيًا."),
            "resection": ("Enter three controls and horizontal circle readings.", "أدخل إحداثيات ثلاث نقاط ضبط وقراءات الدائرة الأفقية."),
            "dem": ("Load two elevation rasters and zoom to your study area before comparing.", "أضف نموذجي ارتفاعات إلى المشروع وكبّر منطقة الدراسة قبل المقارنة."),
            "repeat": ("Match two survey CSVs by point number and map differences.", "طابق نقاط ملفي الرفع برقم النقطة واعرض الفروق على الخريطة."),
            "traverse": ("Balance interior angles and adjust horizontal legs by Bowditch.", "اضبط الزوايا الداخلية ووزّع خطأ القفل الخطي بطريقة بوديتش."),
        }
        labels = [("Service points", "نقاط الخدمات"), ("Population field", "حقل السكان"),
                  ("Service count field", "حقل عدد الخدمات")]
        for i, (label, picker) in enumerate(self.extra_rows):
            visible = key == ("services" if i == 0 else "indicators")
            label.setText(self.t(*labels[i]))
            label.setVisible(visible)
            picker.setVisible(visible)
        if key in self.community_ids:
            self.layer_label.setText(self.t("Neighborhood polygons", "مضلعات الأحياء"))
            self.hint.setText(self.t("Choose neighborhoods and service points; one point per facility.",
                                     "اختر الأحياء ونقاط الخدمات، بنقطة واحدة لكل منشأة.")
                              if key == "services" else
                              self.t("Use the counted neighborhoods. Rates are per 10,000 residents.",
                                     "اختر طبقة الأحياء الناتجة عن العدّ. المعدل لكل ١٠ آلاف نسمة."))
        elif key in self.field_ids:
            instruction = self.t(*FIELD_ACTIONS[key][1])
            self.hint.setText(instruction + " " + self.t(
                "Uses selected features, or the whole layer. Choose a projected metre CRS.",
                "تُستخدم المعالم المحددة أو الطبقة كلها. اختر طبقة بنظام مسقط بالمتر."))
        else:
            self.hint.setText(self.t(*hints.get(key, self.registry.get(key, ("", "")))))
        self.report.clear()

    def choose_crs(self, initial):
        picker = QgsProjectionSelectionDialog(self)
        picker.setLayoutDirection(self.layoutDirection())
        picker.setCrs(initial)
        if picker.exec_():
            crs = picker.crs()
            if not crs.isValid():
                raise ValueError(self.t("Choose a valid CRS", "اختر نظام إحداثيات صالحًا"))
            return crs

    def run(self):
        from .home import remember
        self.report.clear()
        try:
            lines = self.execute()
            if lines:
                self.report.setPlainText("\n".join(lines))
                remember(self.task.currentData(), "success")
        except Exception as error:
            remember(self.task.currentData(), "failed")
            self.report.setPlainText(self.t("Error", "خطأ") + " — " + str(error))

    def execute(self):
        key = self.task.currentData()
        project = QgsProject.instance()
        layer = self.layer.currentLayer()
        if self.layer.isEnabled() and layer is None:
            raise ValueError(self.t("Choose a vector layer", "اختر طبقة متجهة"))
        handlers = {
            "import_xy": lambda: self.import_xy(project),
            "export_xy": lambda: self.save_output(key, layer),
            "pdf": lambda: self.save_output(key, layer),
            "reproject": lambda: self.reproject(project, layer),
            "measure": lambda: measure(layer, self.t),
            "count_layers": lambda: [
                f"{item.name()}   {feature_count(item)}"
                for item in project.mapLayers().values() if isinstance(item, QgsVectorLayer)
            ] or [self.t("No vector layers", "لا توجد طبقات متجهة")],
            "inspect": lambda: inspect(layer, self.t),
            "resection": lambda: resection_dialog(self, self.t),
            "dem": lambda: dem_dialog(self, self.iface.mapCanvas(), self.t),
            "repeat": lambda: compare_dialog(self, self.t),
            "traverse": lambda: traverse_dialog(self, self.t),
            "services": lambda: self.community_result(project, layer, key),
            "indicators": lambda: self.community_result(project, layer, key),
        }
        if key in self.field_ids:
            return run_field_tool(self, key, layer)
        if key not in handlers:
            raise ValueError(self.t("Unknown survey action", "أداة غير معروفة"))
        return handlers[key]()

    def import_xy(self, project):
        path, _ = QFileDialog.getOpenFileName(self, self.task.currentText(), "", "CSV (*.csv)")
        if path:
            crs = self.choose_crs(project.crs())
            if crs:
                result = import_points(path, crs, self.t)
                project.addMapLayer(result)
                return [self.t("Imported points", "النقاط المستوردة") + f"   {result.featureCount()}"]

    def save_output(self, key, layer):
        suffix = "csv" if key == "export_xy" else "pdf"
        path, _ = QFileDialog.getSaveFileName(self, self.task.currentText(), "", f"{suffix.upper()} (*.{suffix})")
        if path:
            if Path(path).suffix.lower() != "." + suffix:
                raise ValueError(self.t("Include the filename extension", "أضف امتداد الملف") + " ." + suffix)
            if key == "export_xy":
                export_points(layer, path, self.t)
            else:
                export_pdf(self.iface.mapCanvas(), path, self.t)
            return [self.t("Saved", "تم الحفظ"), path]

    def reproject(self, project, layer):
        if not layer.crs().isValid():
            raise ValueError(self.t("Missing source CRS", "نظام إحداثيات المصدر غير محدد"))
        target = self.choose_crs(layer.crs())
        if target:
            result = processing.run("native:reprojectlayer", {
                "INPUT": layer, "TARGET_CRS": target, "OUTPUT": "memory:"
            })["OUTPUT"]
            result.setName(f"{layer.name()} ({target.authid() or target.description()})")
            project.addMapLayer(result)
            return [result.name()]

    def community_result(self, project, layer, key):
        if key == "services":
            result = count_services(layer, self.services.currentLayer(), self.t)
        else:
            result = indicators(layer, self.population.currentField(), self.count.currentField(), self.t)
        project.addMapLayer(result)
        self.layer.setLayer(result)
        return [result.name(), self.t("Neighborhoods", "عدد الأحياء") + f"   {result.featureCount()}"]
