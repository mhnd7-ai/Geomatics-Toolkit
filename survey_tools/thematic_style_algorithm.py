"""Thematic Processing adapter. Classification is opt-in."""

import json
from decimal import Decimal, InvalidOperation
from pathlib import Path

from .resilience import monitored
from qgis.core import (
    QgsProcessingAlgorithm,
    QgsProcessingException,
    QgsProcessingOutputFile,
    QgsProcessingParameterBoolean,
    QgsProcessingParameterEnum,
    QgsProcessingParameterFile,
    QgsProcessingParameterFolderDestination,
    QgsProcessingParameterNumber,
    QgsProcessingParameterString,
)

from .classification import METHODS
from .service_workflow import check_cancelled, label
from .thematic_render import SHAPES, render


def class_options(alg, params, context):
    choice = alg.parameterAsEnum(params, "CLASSIFICATION", context)
    if choice == 0:
        return None
    options = {
        "method": METHODS[choice - 1],
        "classes": alg.parameterAsInt(params, "CLASSES", context),
        "precision": alg.parameterAsInt(params, "PRECISION", context),
        "std_interval": alg.parameterAsDouble(params, "INTERVAL", context),
    }
    if options["method"] == "manual":
        text = alg.parameterAsString(params, "BREAKS", context)
        if len(text) > 1024:
            raise ValueError("Manual breaks too long")
        cuts = []
        for token in text.split(","):
            try:
                value = Decimal(token)
            except InvalidOperation as error:
                raise ValueError("Invalid manual break") from error
            if (
                not value.is_finite()
                or value.adjusted() > 308
                or (value and value.adjusted() < -324)
            ):
                raise ValueError("Break outside numeric range")
            if value == value.to_integral_value():
                cuts.append(int(value))
            elif abs(value) >= 2**52 or float(value) == 0:
                raise ValueError("Use representable manual limits")
            else:
                cuts.append(float(value))
        options["breaks"] = cuts
    return options


class ThematicStyle(QgsProcessingAlgorithm):
    def createInstance(self):
        return ThematicStyle()

    def name(self):
        return "thematic_style"

    def displayName(self):
        return label(
            "Render points, categories or numeric classes",
            "رسم النقاط أو الفئات أو التصنيف الرقمي",
        )

    def groupId(self):
        return "globalatlas"

    def group(self):
        return label("Global atlas data", "بيانات الأطلس العالمي")

    def shortHelpString(self):
        return label(
            'Choose a completed 4B data.gpkg. Leave field blank for uniform vector symbols. For numeric fields choose a classification. Manual cuts are comma-separated interior upper limits. Numeric polygons use surface markers. For area fills add JSON e.g. {"role":"density","unit":"people per km2","denominator":"area","credit":"Survey"}. Load style.qml on the same layer.',
            "اختر طبقة 4B واترك الحقل فارغاً للرموز الموحدة. للقيم الرقمية اختر التصنيف. اكتب الحدود اليدوية الداخلية بفواصل إنجليزية. تظهر رموز داخل المضلعات. لتلوين المساحات أدخل نوع المؤشر والوحدة والمقام والمصدر بصيغة JSON. حمّل style.qml على نفس الطبقة.",
        )

    def initAlgorithm(self, config=None):
        self.addParameter(
            QgsProcessingParameterFile("SOURCE", label("4B layer", "طبقة 4B"))
        )
        self.addParameter(
            QgsProcessingParameterString(
                "FIELD", label("Attribute", "الحقل"), optional=True
            )
        )
        self.addParameter(
            QgsProcessingParameterEnum(
                "PALETTE",
                label("Palette", "الألوان"),
                options=["Blue / أزرق", "Teal / فيروزي"],
                defaultValue=0,
            )
        )
        self.addParameter(
            QgsProcessingParameterEnum(
                "SHAPE",
                label("Point marker", "رمز النقطة"),
                options=list(SHAPES),
                defaultValue=0,
            )
        )
        self.addParameter(
            QgsProcessingParameterNumber(
                "SIZE",
                label("Point size (mm)", "حجم النقطة (مم)"),
                type=QgsProcessingParameterNumber.Double,
                defaultValue=3.2,
                minValue=1,
                maxValue=12,
            )
        )
        self.addParameter(
            QgsProcessingParameterFolderDestination(
                "OUTPUT", label("New folder", "مجلد جديد")
            )
        )
        self.addParameter(
            QgsProcessingParameterEnum(
                "CLASSIFICATION",
                label("Numeric classification", "التصنيف الرقمي"),
                options=[
                    "Off / بدون",
                    "Equal interval / فواصل متساوية",
                    "Quantile / كميات متساوية",
                    "Jenks / فواصل طبيعية",
                    "Standard deviation / انحراف معياري",
                    "Pretty / حدود مبسطة",
                    "Manual / يدوي",
                ],
                defaultValue=0,
            )
        )
        self.addParameter(
            QgsProcessingParameterNumber(
                "CLASSES",
                label("Classes", "عدد الفئات"),
                defaultValue=5,
                minValue=2,
                maxValue=12,
            )
        )
        self.addParameter(
            QgsProcessingParameterNumber(
                "PRECISION",
                label("Minimum decimal places", "أقل عدد للمنازل العشرية"),
                defaultValue=2,
                minValue=0,
                maxValue=17,
            )
        )
        self.addParameter(
            QgsProcessingParameterNumber(
                "INTERVAL",
                label("Standard deviation step", "خطوة الانحراف المعياري"),
                type=QgsProcessingParameterNumber.Double,
                defaultValue=1,
                minValue=0,
            )
        )
        self.addParameter(
            QgsProcessingParameterString(
                "BREAKS",
                label("Manual cuts (e.g. 10,20)", "حدود يدوية مثل 10,20"),
                optional=True,
            )
        )
        self.addParameter(QgsProcessingParameterString(
            "CHOROPLETH", label("Numeric polygons (JSON)", "المضلعات الرقمية (JSON)"),
            multiLine=True, optional=True))
        self.addParameter(QgsProcessingParameterBoolean(
            "PROPORTIONAL", label("Proportional circles for counts (size = maximum diameter)",
                                  "دوائر نسبية للأعداد (الحجم هو أكبر قطر)"), defaultValue=False))
        self.addParameter(QgsProcessingParameterNumber(
            "REFERENCE_MAX", label("Shared maximum count (blank = automatic)", "أكبر عدد مشترك (فارغ للتحديد التلقائي)"),
            type=QgsProcessingParameterNumber.Double, optional=True))
        self.addParameter(QgsProcessingParameterNumber(
            "MIN_DIAMETER", label("Minimum positive diameter (mm, 0 = proportional)", "أقل قطر موجب (مم، صفر للتناسب الدقيق)"),
            type=QgsProcessingParameterNumber.Double, defaultValue=0, minValue=0, maxValue=12))
        for k in ("PNG", "QML", "JSON"):
            self.addOutput(QgsProcessingOutputFile(k, k))

    @monitored
    def processAlgorithm(self, parameters, context, feedback):
        dest = Path(self.parameterAsString(parameters, "OUTPUT", context))
        try:
            raw = self.parameterAsString(parameters, "CHOROPLETH", context).strip()
            settings = json.loads(raw) if raw else None
            options = class_options(self, parameters, context)
            if raw and (not isinstance(settings, dict) or options is None):
                raise ValueError("Select a classification and provide a JSON object")
            auto = settings.pop("auto_classes", False) if settings else False
            if type(auto) is not bool:
                raise ValueError("auto_classes must be boolean")
            if auto:
                options["classes"] = "auto"
            report = render(
                self.parameterAsFile(parameters, "SOURCE", context),
                dest,
                self.parameterAsString(parameters, "FIELD", context),
                self.parameterAsEnum(parameters, "PALETTE", context),
                SHAPES[self.parameterAsEnum(parameters, "SHAPE", context)],
                self.parameterAsDouble(parameters, "SIZE", context),
                lambda: check_cancelled(feedback),
                classification=options, choropleth=settings,
                reference_maximum=(self.parameterAsDouble(parameters, "REFERENCE_MAX", context)
                                   if parameters.get("REFERENCE_MAX") not in (None, "") else None),
                minimum_mm=self.parameterAsDouble(parameters, "MIN_DIAMETER", context),
                proportional=self.parameterAsBool(parameters, "PROPORTIONAL", context),
            )
            if report["selected"] == "proportional" or report.get("placement"):
                for warning in report["warnings"]:
                    feedback.pushWarning(warning)
            for warning in report.get("classification", {}).get("warnings", []):
                feedback.pushWarning(warning)
        except (
            ValueError,
            KeyError,
            TypeError,
            IndexError,
            OSError,
            RuntimeError,
        ) as exc:
            raise QgsProcessingException(str(exc)) from exc
        return {
            "OUTPUT": str(dest),
            "PNG": str(dest / "preview.png"),
            "QML": str(dest / "style.qml"),
            "JSON": str(dest / "map.json"),
        }
