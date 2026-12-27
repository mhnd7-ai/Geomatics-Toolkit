"""Processing adapter for 4C.2."""
from pathlib import Path
from qgis.core import (
    QgsProcessingAlgorithm, QgsProcessingException, QgsProcessingParameterFile,
    QgsProcessingParameterString, QgsProcessingParameterEnum, QgsProcessingParameterNumber,
    QgsProcessingParameterFolderDestination, QgsProcessingOutputFile,
)
from .service_workflow import label, check_cancelled
from .thematic_render import render, SHAPES


class ThematicStyle(QgsProcessingAlgorithm):
    def createInstance(self):
        return ThematicStyle()

    def name(self):
        return "thematic_style"

    def displayName(self):
        return label("Render points or categories", "رسم النقاط أو الفئات")

    def groupId(self):
        return "globalatlas"

    def group(self):
        return label("Global atlas data", "بيانات الأطلس العالمي")

    def shortHelpString(self):
        return label("Choose a completed 4B data.gpkg. Leave field blank for uniform points. Load style.qml on that layer to edit symbols.",
                     "اختر طبقة 4B واترك الحقل فارغاً للنقاط الموحدة. حمّل style.qml على الطبقة لتعديل الرموز.")

    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterFile("SOURCE", label("4B layer", "طبقة 4B")))
        self.addParameter(QgsProcessingParameterString("FIELD", label("Category field", "حقل الفئات"), optional=True))
        self.addParameter(QgsProcessingParameterEnum("PALETTE", label("Palette", "الألوان"),
                          options=["Blue / أزرق", "Teal / فيروزي"], defaultValue=0))
        self.addParameter(QgsProcessingParameterEnum("SHAPE", label("Point marker", "رمز النقطة"),
                          options=list(SHAPES), defaultValue=0))
        self.addParameter(QgsProcessingParameterNumber("SIZE", label("Point size (mm)", "حجم النقطة (مم)"),
                          type=QgsProcessingParameterNumber.Double, defaultValue=3.2, minValue=1, maxValue=12))
        self.addParameter(QgsProcessingParameterFolderDestination("OUTPUT", label("New folder", "مجلد جديد")))
        for k in ("PNG", "QML", "JSON"):
            self.addOutput(QgsProcessingOutputFile(k, k))

    def processAlgorithm(self, parameters, context, feedback):
        dest = Path(self.parameterAsString(parameters, "OUTPUT", context))
        try:
            render(self.parameterAsFile(parameters, "SOURCE", context), dest,
                   self.parameterAsString(parameters, "FIELD", context),
                   self.parameterAsEnum(parameters, "PALETTE", context),
                   SHAPES[self.parameterAsEnum(parameters, "SHAPE", context)],
                   self.parameterAsDouble(parameters, "SIZE", context),
                   lambda: check_cancelled(feedback))
        except (ValueError, KeyError, TypeError, IndexError, OSError, RuntimeError) as exc:
            raise QgsProcessingException(str(exc)) from exc
        return dict(OUTPUT=str(dest), PNG=str(dest / "preview.png"),
                    QML=str(dest / "style.qml"), JSON=str(dest / "map.json"))
