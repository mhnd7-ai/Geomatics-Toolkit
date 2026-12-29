from pathlib import Path

import processing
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
from .community import ACTIONS, count_services, indicators
from .field_tools import dem_dialog, resection_dialog
from .field_geometry import TOOLS, run_field_tool
from .survey_dialogs import compare_dialog, traverse_dialog
from .operations import export_pdf, export_points, import_points, inspect, measure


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
            if getattr(existing, "retiring", False):
                # Reloaded while a cancelled workflow still holds it.
                existing.retiring = False
                self.provider = existing
            else:
                self.provider = SurveyProvider()
                registry.addProvider(self.provider)

    def initGui(self):
        from .health_panel import HealthPanel
        self.health = HealthPanel(self.iface.mainWindow())
        self.initProcessing()
        self.action = QAction(self.menu, self.iface.mainWindow())
        self.action.triggered.connect(self.open)
        self.iface.addPluginToMenu(self.menu, self.action)
        self.automation = QAction("Automation | الأتمتة", self.iface.mainWindow())
        self.automation.triggered.connect(self.open_workflow)
        self.iface.addPluginToMenu(self.menu, self.automation)

        self.navigator = QAction("Home | الرئيسية", self.iface.mainWindow())
        self.navigator.triggered.connect(self.home)
        self.iface.addPluginToMenu(self.menu, self.navigator)

        self.globe_action = QAction(
            QgsApplication.getThemeIcon("/mActionZoomFullExtent.svg"),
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
        if hasattr(self, "globe_action"):
            self.iface.removePluginMenu(self.menu, self.globe_action)
            if hasattr(self.iface, "removeToolBarIcon"):
                self.iface.removeToolBarIcon(self.globe_action)
            self.globe_action.deleteLater()
            del self.globe_action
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
        if hasattr(self, "action"):
            self.iface.removePluginMenu(self.menu, self.action)
            self.iface.removePluginMenu(self.menu, self.navigator)
            self.navigator.deleteLater()
            self.action.deleteLater()
            self.iface.removePluginMenu(self.menu, self.automation)
            self.automation.deleteLater()

    def _provider_release(self):
        """Detach the provider and return the callback that removes it."""
        provider = self.__dict__.pop("provider", None)
        if provider is not None:
            provider.retiring = True

        def release():
            # A reload may have claimed the provider in the meantime.
            if provider is not None and getattr(provider, "retiring", False):
                provider.retiring = False
                QgsApplication.processingRegistry().removeProvider(provider)

        return release

    def open(self):
        dialog = SurveyDialog(self.iface)
        dialog.exec_()
        dialog.deleteLater()


class SurveyDialog(QDialog):
    actions = [
        ("Import CSV points", "استيراد نقاط CSV"),
        ("Export XY points to CSV", "تصدير إحداثيات النقاط إلى CSV"),
        ("Transform layer coordinates", "تحويل إحداثيات الطبقة"),
        ("Measure length or area", "حساب الأطوال أو المساحات"),
        ("Count features by layer", "حصر المعالم حسب الطبقة"),
        ("Export current map to PDF", "تصدير الخريطة الحالية إلى PDF"),
        ("Check survey data", "فحص البيانات المساحية"),
        ("Three-point resection", "التقاطع العكسي بثلاث نقاط"),
        ("Compare two DEMs", "مقارنة نموذجي ارتفاعات"),
        ("Compare repeat surveys", "مقارنة رفعتين مساحيتين"),
        ("Adjust closed traverse", "ضبط الترافيرس المغلق"),
    ] + [tool[0] for tool in TOOLS] + ACTIONS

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
        index = max(self.task.currentIndex(), 0)
        self.task.blockSignals(True)
        self.task.clear()
        self.task.addItems([self.t(*pair) for pair in self.actions])
        self.task.setCurrentIndex(index)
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
        index = self.task.currentIndex()
        self.layer.setEnabled(index in (1, 2, 3, 6) or index >= 11)
        self.layer_label.setText(self.t("Layer", "الطبقة"))
        hints = [
            ("UTF-8 CSV with id,x,y. Choose the source CRS. Imported points form a temporary layer.", "ملف CSV بترميز UTF-8 وأعمدة id,x,y. اختر نظام إحداثيات المصدر. تُضاف النقاط إلى طبقة مؤقتة."),
            ("Writes id,x,y in the layer CRS. Only XY coordinates are exported.", "يكتب الأعمدة id,x,y بنظام الطبقة ويصدّر الإحداثيات الأفقية فقط."),
            ("Creates a temporary layer in the target CRS.", "ينشئ طبقة مؤقتة بنظام الإحداثيات المستهدف."),
            ("WGS84 ellipsoidal length in metres or area in square metres for every feature.", "قياسات إهليلجية على WGS84 لكل معلم، بالمتر للأطوال وبالمتر المربع للمساحات."),
            ("Counts all features in each vector layer in the project.", "يحسب عدد المعالم في كل طبقة متجهة بالمشروع."),
            ("Exports visible map layers at the current view.", "يصدّر الطبقات الظاهرة ضمن نطاق العرض الحالي."),
            ("Checks the CRS, empty or invalid geometries, and coincident XY points.", "يفحص نظام الإحداثيات والهندسات الفارغة وغير الصالحة والنقاط المتطابقة أفقيًا."),
            ("Enter three controls and horizontal circle readings.", "أدخل إحداثيات ثلاث نقاط ضبط وقراءات الدائرة الأفقية."),
            ("Load two elevation rasters and zoom to your study area before comparing.", "أضف نموذجي ارتفاعات إلى المشروع وكبّر منطقة الدراسة قبل المقارنة."),
            ("Match two survey CSVs by point number and map differences.", "طابق نقاط ملفي الرفع برقم النقطة واعرض الفروق على الخريطة."),
            ("Balance interior angles and adjust horizontal legs by Bowditch.", "اضبط الزوايا الداخلية ووزّع خطأ القفل الخطي بطريقة بوديتش."),
        ]
        community_index = index - (len(self.actions) - len(ACTIONS))
        labels = [("Service points", "نقاط الخدمات"), ("Population field", "حقل السكان"),
                  ("Service count field", "حقل عدد الخدمات")]
        for i, (label, picker) in enumerate(self.extra_rows):
            visible = community_index == (0 if i == 0 else 1)
            label.setText(self.t(*labels[i]))
            label.setVisible(visible)
            picker.setVisible(visible)
        if community_index >= 0:
            self.layer_label.setText(self.t("Neighborhood polygons", "مضلعات الأحياء"))
            self.hint.setText(self.t("Choose neighborhoods and service points; one point per facility.",
                                     "اختر الأحياء ونقاط الخدمات، بنقطة واحدة لكل منشأة.")
                              if community_index == 0 else
                              self.t("Use the counted neighborhoods. Rates are per 10,000 residents.",
                                     "اختر طبقة الأحياء الناتجة عن العدّ. المعدل لكل ١٠ آلاف نسمة."))
        elif index >= 11:
            instruction = self.t(*TOOLS[index - 11][1])
            self.hint.setText(instruction + " " + self.t(
                "Uses selected features, or the whole layer. Choose a projected metre CRS.",
                "تُستخدم المعالم المحددة أو الطبقة كلها. اختر طبقة بنظام مسقط بالمتر."))
        else:
            self.hint.setText(self.t(*hints[index]))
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
                remember(self.task.currentIndex(), "success")
        except Exception as error:
            remember(self.task.currentIndex(), "failed")
            self.report.setPlainText(self.t("Error", "خطأ") + " — " + str(error))

    def execute(self):
        index = self.task.currentIndex()
        project = QgsProject.instance()
        layer = self.layer.currentLayer()
        if self.layer.isEnabled() and layer is None:
            raise ValueError(self.t("Choose a vector layer", "اختر طبقة متجهة"))
        if index == 0:
            path, _ = QFileDialog.getOpenFileName(self, self.task.currentText(), "", "CSV (*.csv)")
            if path:
                crs = self.choose_crs(project.crs())
                if crs:
                    result = import_points(path, crs, self.t)
                    project.addMapLayer(result)
                    return [self.t("Imported points", "النقاط المستوردة") + f"   {result.featureCount()}"]
        elif index in (1, 5):
            suffix = "csv" if index == 1 else "pdf"
            path, _ = QFileDialog.getSaveFileName(self, self.task.currentText(), "", f"{suffix.upper()} (*.{suffix})")
            if path:
                if Path(path).suffix.lower() != "." + suffix:
                    raise ValueError(self.t("Include the filename extension", "أضف امتداد الملف") + " ." + suffix)
                if index == 1:
                    export_points(layer, path, self.t)
                else:
                    export_pdf(self.iface.mapCanvas(), path, self.t)
                return [self.t("Saved", "تم الحفظ"), path]
        elif index == 2:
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
        elif index == 3:
            return measure(layer, self.t)
        elif index == 4:
            return [f"{item.name()}   {feature_count(item)}"
                    for item in project.mapLayers().values() if isinstance(item, QgsVectorLayer)
                    ] or [self.t("No vector layers", "لا توجد طبقات متجهة")]
        elif index == 6:
            return inspect(layer, self.t)
        elif index == 7:
            return resection_dialog(self, self.t)
        elif index == 8:
            return dem_dialog(self, self.iface.mapCanvas(), self.t)
        elif index == 9:
            return compare_dialog(self, self.t)
        elif index == 10:
            return traverse_dialog(self, self.t)
        elif index >= len(self.actions) - len(ACTIONS):
            if index == len(self.actions) - 2:
                result = count_services(layer, self.services.currentLayer(), self.t)
            else:
                result = indicators(layer, self.population.currentField(), self.count.currentField(), self.t)
            project.addMapLayer(result)
            self.layer.setLayer(result)
            return [result.name(), self.t("Neighborhoods", "عدد الأحياء") + f"   {result.featureCount()}"]
        elif index >= 11:
            return run_field_tool(self, index - 11, layer)
