"""Processing entry point for an offline thematic plan."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from .resilience import monitored
from qgis.core import (QgsProcessingAlgorithm, QgsProcessingException,
                       QgsProcessingParameterFile, QgsProcessingParameterString,
                       QgsProcessingParameterEnum, QgsProcessingParameterFileDestination)
from .service_workflow import label, check_cancelled
from .publication import publish
from .thematic import plan, METHODS, ROLES


class ThematicPlan(QgsProcessingAlgorithm):
    def createInstance(self):
        return ThematicPlan()

    def name(self):
        return "thematic_plan"

    def displayName(self):
        return label("Plan thematic map", "تخطيط خريطة موضوعية")

    def groupId(self):
        return "globalatlas"

    def group(self):
        return label("Global atlas data", "بيانات الأطلس العالمي")

    def shortHelpString(self):
        return label("Choose a completed 4B layer. Declare field meaning for quantitative maps. Saves a JSON plan only.",
                     "اختر طبقة من مخرجات 4B وحدد معنى الحقل. الناتج خطة JSON فقط.")

    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterFile("SOURCE", label("4B layer", "طبقة 4B")))
        self.addParameter(QgsProcessingParameterString("FIELD", label("Attribute", "الحقل"), optional=True))
        for name, title, choices in (("ROLE", label("Meaning", "معنى الحقل"), ROLES),
                                     ("METHOD", label("Map type", "نوع الخريطة"), METHODS)):
            self.addParameter(QgsProcessingParameterEnum(name, title, options=list(choices), defaultValue=0))
        self.addParameter(QgsProcessingParameterFileDestination("OUTPUT", label("Plan", "الخطة"), "JSON (*.json)"))

    @monitored
    def processAlgorithm(self, parameters, context, feedback):
        def check():
            check_cancelled(feedback)
        try:
            report = plan(self.parameterAsFile(parameters, "SOURCE", context),
                          self.parameterAsString(parameters, "FIELD", context),
                          ROLES[self.parameterAsEnum(parameters, "ROLE", context)],
                          METHODS[self.parameterAsEnum(parameters, "METHOD", context)], check)
            dest = Path(self.parameterAsFileOutput(parameters, "OUTPUT", context))
            with TemporaryDirectory(dir=dest.parent) as tmp:
                src = Path(tmp) / "plan.json"
                src.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf8")
                publish(src, dest, check)
            feedback.pushInfo(report["selected"])
            return {"OUTPUT": str(dest)}
        except (ValueError, KeyError, TypeError, IndexError, OSError, RuntimeError) as exc:
            raise QgsProcessingException(str(exc)) from exc
