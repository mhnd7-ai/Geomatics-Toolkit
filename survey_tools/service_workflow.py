"""QGIS Processing entry point for the two existing neighborhood operations."""
import os
from .publication import publish
from pathlib import Path
from tempfile import TemporaryDirectory

from qgis.PyQt.QtCore import QMetaType
from .resilience import monitored
from qgis.core import (
    Qgis, QgsFeatureRequest, QgsField, QgsProcessing, QgsProcessingAlgorithm,
    QgsProcessingException, QgsProcessingParameterField, QgsProcessingParameterFileDestination,
    QgsProcessingParameterVectorLayer, QgsProcessingProvider, QgsSpatialIndex,
    QgsVectorFileWriter, edit,
)

from .community import check_new_fields, count_services, indicators


def label(en, ar):
    return f"{en} | {ar}"


def check_cancelled(feedback):
    if feedback.isCanceled():
        raise QgsProcessingException(label("Cancelled", "تم الإلغاء"))


def flag_boundaries(result, services, context, feedback):
    """Flag all touching neighborhoods without changing native service counts."""
    index = QgsSpatialIndex(result.getFeatures(), flags=QgsSpatialIndex.FlagStoreFeatureGeometries)
    request = QgsFeatureRequest().setDestinationCrs(result.crs(), context.transformContext())
    flagged = set()
    for feature in services.getFeatures(request):
        check_cancelled(feedback)
        geometry = feature.geometry()
        if geometry.isEmpty():
            continue
        parts = geometry.asGeometryCollection() if geometry.isMultipart() else [geometry]
        for point in parts:
            hits = []
            for fid in index.intersects(point.boundingBox()):
                polygon = index.geometry(fid)
                if polygon.intersects(point):
                    hits.append(fid)
                    if polygon.touches(point):
                        flagged.add(fid)
            if len(hits) > 1:
                flagged.update(hits)
    with edit(result):
        if not result.addAttribute(QgsField("needs_review", QMetaType.Type.Int)):
            raise QgsProcessingException(label("Cannot add review field", "تعذر إضافة حقل المراجعة"))
        column = result.fields().indexFromName("needs_review")
        for feature in result.getFeatures():
            check_cancelled(feedback)
            if not result.changeAttributeValue(feature.id(), column, int(feature.id() in flagged)):
                raise QgsProcessingException(label("Cannot flag neighborhood", "تعذر تحديد الحي للمراجعة"))
    return len(flagged)


class ServiceAnalysis(QgsProcessingAlgorithm):
    def name(self):
        return "neighborhood_services"

    def displayName(self):
        return label("Neighborhood service indicators", "مؤشرات خدمات الأحياء")

    def shortHelpString(self):
        return label("Count services and calculate population indicators in a new GeoPackage. "
                     "Check needs_review=1 for boundary or overlapping assignments.",
                     "احسب الخدمات ومؤشرات السكان في ملف GeoPackage جديد. "
                     "راجع الأحياء ذات القيمة needs_review=1 بسبب نقاط على الحدود أو داخل أكثر من حي.")

    def createInstance(self):
        return ServiceAnalysis()

    def flags(self):
        # The shared operations access the project and live vector layers.
        return super().flags() | Qgis.ProcessingAlgorithmFlag.NoThreading

    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterVectorLayer(
            "AREAS", label("Neighborhoods", "الأحياء"), [QgsProcessing.TypeVectorPolygon]))
        self.addParameter(QgsProcessingParameterVectorLayer(
            "SERVICES", label("Services", "الخدمات"), [QgsProcessing.TypeVectorPoint]))
        self.addParameter(QgsProcessingParameterField(
            "POPULATION", label("Population", "السكان"), parentLayerParameterName="AREAS",
            type=QgsProcessingParameterField.Numeric))
        self.addParameter(QgsProcessingParameterFileDestination(
            "OUTPUT", label("New GeoPackage", "ملف GeoPackage جديد"), "GeoPackage (*.gpkg)"))

    @monitored
    def processAlgorithm(self, parameters, context, feedback):
        path = Path(self.parameterAsFileOutput(parameters, "OUTPUT", context))
        if path.suffix.lower() != ".gpkg" or not path.parent.is_dir() or os.path.lexists(path):
            raise QgsProcessingException(label("Choose a new .gpkg file", "اختر ملف .gpkg جديدًا"))
        areas = self.parameterAsVectorLayer(parameters, "AREAS", context)
        services = self.parameterAsVectorLayer(parameters, "SERVICES", context)
        population = self.parameterAsString(parameters, "POPULATION", context)
        check_cancelled(feedback)
        try:
            check_new_fields(areas, ["needs_review"], label)
            counted = count_services(areas, services, label)
            feedback.setProgress(35)
            check_cancelled(feedback)
            result = indicators(counted, population, "service_count", label)
            feedback.setProgress(65)
            check_cancelled(feedback)
            total = flag_boundaries(result, services, context, feedback)
        except (ValueError, RuntimeError) as exc:
            raise QgsProcessingException(str(exc)) from exc
        feedback.pushInfo(label("Neighborhoods to review", "عدد الأحياء للمراجعة") + f" = {total}")
        feedback.setProgress(85)
        check_cancelled(feedback)
        options = QgsVectorFileWriter.SaveVectorOptions()
        options.driverName = "GPKG"
        options.layerName = "indicators"
        try:
            with TemporaryDirectory(dir=path.parent) as folder:
                staged = Path(folder) / "result.gpkg"
                code, *_ = QgsVectorFileWriter.writeAsVectorFormatV3(
                    result, str(staged), context.transformContext(), options)
                if code != QgsVectorFileWriter.NoError:
                    raise QgsProcessingException(label("GeoPackage export failed", "فشل تصدير الملف"))
                check_cancelled(feedback)
                publish(staged, path, lambda: check_cancelled(feedback))
        except OSError as exc:
            raise QgsProcessingException(label("Cannot create new GeoPackage", "تعذر إنشاء الملف الجديد")) from exc
        feedback.setProgress(100)
        return {"OUTPUT": str(path)}


class SurveyProvider(QgsProcessingProvider):
    def id(self):
        return "surveytools"

    def name(self):
        return label("Survey Tools", "أدوات المساحة")

    def loadAlgorithms(self):
        from .geo_algorithm import TITLES, AtlasData
        from .thematic_algorithm import ThematicPlan
        self.addAlgorithm(ThematicPlan())
        from .thematic_style_algorithm import ThematicStyle
        self.addAlgorithm(ThematicStyle())
        from .population_services import PopulationServices
        self.addAlgorithm(PopulationServices())
        from .accuracy_algorithm import PopulationAccuracy
        self.addAlgorithm(PopulationAccuracy())
        from .source_algorithm import SourceChoice
        self.addAlgorithm(SourceChoice())
        from .national import National
        self.addAlgorithm(National())
        from .indicator_algorithm import Indicators
        self.addAlgorithm(Indicators())
        from .health_algorithm import HealthMap, HealthTables, WorldCoverage
        self.addAlgorithm(WorldCoverage())
        self.addAlgorithm(HealthTables())
        self.addAlgorithm(HealthMap())
        from .facility_atlas import FacilityAtlas
        self.addAlgorithm(FacilityAtlas())
        from .area_report import AreaReport
        self.addAlgorithm(AreaReport())
        from .earth_engine import EarthEngineTask
        self.addAlgorithm(EarthEngineTask())
        from .earth_engine_cloud import EarthEngineCloud
        self.addAlgorithm(EarthEngineCloud())
        from .facility_satellite import FacilitySatellite
        self.addAlgorithm(FacilitySatellite())
        from .facility_review import FacilityReview
        self.addAlgorithm(FacilityReview())
        from .hospital_algorithm import HospitalExtract, HospitalReview, HospitalDashboard
        self.addAlgorithm(HospitalExtract())
        self.addAlgorithm(HospitalReview())
        self.addAlgorithm(HospitalDashboard())
        for name in TITLES:
            self.addAlgorithm(AtlasData(name))
        self.addAlgorithm(ServiceAnalysis())
        from .workflow_algorithm import WorkflowAlgorithm
        from .atlas import AtlasAlgorithm
        self.addAlgorithm(AtlasAlgorithm())
        self.addAlgorithm(WorkflowAlgorithm())
