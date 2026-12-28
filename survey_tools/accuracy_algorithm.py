"""QGIS entry point for matched regional counts."""
import csv
import json
from pathlib import Path
from qgis.core import (QgsProcessingAlgorithm, QgsProcessingException, QgsProcessingOutputFile,
                       QgsProcessingParameterFile, QgsProcessingParameterFolderDestination)
from .geo_store import filehash
from .pages import collection
from .population_accuracy import compare
from .service_workflow import check_cancelled, label


class PopulationAccuracy(QgsProcessingAlgorithm):
    def name(self):
        return "population_accuracy"

    def displayName(self):
        return label("Compare population counts by year", "مقارنة أعداد السكان حسب السنة")

    def groupId(self):
        return "globalatlas"

    def group(self):
        return label("Global atlas data", "بيانات الأطلس العالمي")

    def createInstance(self):
        return PopulationAccuracy()

    def shortHelpString(self):
        return label("CSV: code,year,official,worldpop,ghsl,gpw. For partial sums append worldpop_coverage,ghsl_coverage,gpw_coverage (fractions). Alternatively append _valid and _all weights for each model in order. Partial counts enter a separate zero-fill scenario only. Leave missing totals blank.",
                     "يمكن استخدام أوزان الخلايا الصالحة والكلية لكل مصدر أو إضافة نسب التغطية للمجاميع الجزئية لتحليلها منفصلة بافتراض صفر للخلايا المفقودة واترك القيم المفقودة فارغة. افصل السنوات والمنتجات المختلفة.")

    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterFile("TABLE", label("Population CSV", "جدول السكان")))
        self.addParameter(QgsProcessingParameterFolderDestination("OUTPUT", label("New folder", "مجلد جديد")))
        self.addOutput(QgsProcessingOutputFile("JSON", "JSON"))

    def processAlgorithm(self, parameters, context, feedback):
        path = Path(self.parameterAsFile(parameters,"TABLE",context))
        dest = Path(self.parameterAsString(parameters,"OUTPUT",context))

        def check():
            check_cancelled(feedback)

        try:
            digest = filehash(path, check)
            results = compare(path, check)
            if any(group.get("partial_sources") for group in results.values()):
                feedback.pushWarning(label(
                    "Masked cells may contain positive counts. Zero-fill results are hypothetical.",
                    "قد تحتوي الخلايا المحجوبة على سكان. نتائج افتراض الصفر تقديرية فقط."))
            with collection(dest, check) as stage:
                if digest != filehash(path, check):
                    raise ValueError("Table changed")
                data = dict(input_sha256=digest, years=results, units="people unless marked pct",
                            warning="Boundary, epoch definition and reference independence require external verification")
                (stage/"accuracy.json").write_text(json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2), encoding="utf-8")
        except (ValueError, csv.Error, OSError) as exc:
            raise QgsProcessingException(str(exc)) from exc
        return dict(OUTPUT=str(dest), JSON=str(dest/"accuracy.json"))
