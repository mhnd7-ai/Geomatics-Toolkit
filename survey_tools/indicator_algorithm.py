"""Join reviewed thematic indicators to F7 census packages."""
import json
from pathlib import Path

from qgis.PyQt.QtCore import QMetaType
from qgis.core import (QgsFeatureRequest, QgsField, QgsProcessingAlgorithm, QgsProcessingException,
                       QgsProcessingOutputFile, QgsProcessingParameterBoolean, QgsProcessingParameterFile,
                       QgsProcessingParameterFolderDestination, QgsVariantUtils, QgsVectorLayer, edit)

from .census_boundaries import BOUNDARIES
from .geo_import import save
from .geo_store import filehash
from .indicators import read, select
from .pages import collection
from .resilience import monitored
from .service_workflow import check_cancelled, label


def regions(layer, key, check):
    if not layer.isValid() or layer.geometryType() != 2 or layer.fields().indexOf(key) < 0:
        raise ValueError("Expected census polygons and code field")
    codes = set()
    for feature in layer.getFeatures(QgsFeatureRequest().setFlags(QgsFeatureRequest.NoGeometry)):
        check()
        code = str(feature[key])
        if QgsVariantUtils.isNull(feature[key]) or not code.strip() or code in codes:
            raise ValueError("Empty or repeated area code")
        codes.add(code)
    return codes


def census_layer(source, check, verify_hash):
    report, source_hash = read(source)
    scope = report["scope"]
    boundary = report["boundaries"]
    path = source.parent / "data.gpkg"
    if (not isinstance(scope, list) or len(scope) != 3 or type(scope[1]) is not int
            or type(scope[2]) is not int or tuple(scope) not in BOUNDARIES
            or boundary["year"] != scope[2] or path.is_symlink()
            or (verify_hash and filehash(path, check) != boundary["output_sha256"])):
        raise ValueError("Incompatible census package or changed GeoPackage")
    key = boundary["key"]
    pinned = BOUNDARIES[tuple(scope)]
    if key != pinned[3] or boundary["sha256"] != pinned[1]:
        raise ValueError("Boundary edition mismatch")
    base = QgsVectorLayer(str(path), "census", "ogr")
    codes = regions(base, key, check)
    if len(codes) != boundary["matched"] or len(codes) != report["regions"]:
        raise ValueError("Incomplete census package")
    return report, source_hash, base, key, codes


def prepare(source, catalog, partial, check, verify_hash):
    report, source_hash, base, key, codes = census_layer(source, check, verify_hash)
    scope = report["scope"]
    data, digest = read(catalog)
    columns, details = select(data, scope, codes, partial, check)
    return report, source_hash, base, key, codes, digest, columns, details


def combine(source, catalog, dest, partial, context, feedback):
    def check():
        check_cancelled(feedback)

    report, source_hash, base, key, codes, digest, columns, details = prepare(source, catalog, partial, check, True)
    feedback.pushWarning(label("Publisher classifications are user declarations", "تصنيف المصادر حسب الفهرس المحلي"))
    for name, info in details.items():
        if info["missing"] or info["selected"] or info["declared_kind"] != "official":
            feedback.pushWarning(f"{name}: {info['declared_kind']} #{info['selected'] + 1}, {info['matched']}/{len(codes)}")
    audit = dict(census=report, source_sha256=source_hash, catalogue_sha256=digest,
                 indicators=details, classifications="user declared")
    write_indicators(base, key, codes, columns, audit, dest, context, check)


def write_indicators(base, key, codes, columns, audit, dest, context, check):
    details = audit["indicators"]
    result = base.materialize(QgsFeatureRequest())
    with edit(result):
        indices = {}
        for name in columns:
            field = "f8_" + name
            if result.fields().lookupField(field) >= 0 or not result.addAttribute(QgsField(field, QMetaType.Type.Double)):
                raise ValueError("Cannot create " + field)
            result.updateFields()
            indices[name] = result.fields().indexOf(field)
            details[name]["field"] = field
        for row in result.getFeatures():
            check()
            values = {idx: columns[name].get(str(row[key])) for name, idx in indices.items()}
            if not result.changeAttributeValues(row.id(), values):
                raise ValueError("Indicator join failed")
    with collection(dest, check) as stage:
        meta = {}
        stats = save(result, stage, {}, meta, context.transformContext(), check)
        if stats["written"] != len(codes) or stats["invalid"] or stats["empty"]:
            raise ValueError("Incomplete polygon export")
        saved = QgsVectorLayer(str(stage / "data.gpkg"), "verification", "ogr")
        if regions(saved, key, check) != codes:
            raise ValueError("Changed area codes")
        for row in saved.getFeatures():
            check()
            for name, values in columns.items():
                v = row["f8_" + name]
                if (None if QgsVariantUtils.isNull(v) else v) != values.get(str(row[key])):
                    raise ValueError("Indicator verification failed")
        del saved
        audit["output_sha256"] = meta["sha256"]
        (stage / "indicators.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2, allow_nan=False),
                                                encoding="utf-8")


class Indicators(QgsProcessingAlgorithm):
    def name(self):
        return "multidomain_indicators"

    def displayName(self):
        return label("Join indicators across domains", "ربط مؤشرات من مجالات متعددة")

    def groupId(self):
        return "globalatlas"

    def group(self):
        return label("Global atlas data", "بيانات الأطلس العالمي")

    def createInstance(self):
        return Indicators()

    def shortHelpString(self):
        return label("Use source.json from a census export with boundaries and a reviewed local indicator catalogue. "
                     "Missing values stay NULL. Check declared sources before use.",
                     "استخدم ملف مصدر التعداد مع الحدود وفهرس مؤشرات محلي مُراجع. القيم المفقودة تظل فارغة.")

    def initAlgorithm(self, config=None):
        for key, text in (("SOURCE", label("Census source.json", "ملف مصدر التعداد")),
                          ("CATALOG", label("Reviewed indicator JSON", "فهرس المؤشرات المراجع"))):
            self.addParameter(QgsProcessingParameterFile(key, text, extension="json"))
        self.addParameter(QgsProcessingParameterBoolean("PARTIAL", label("Allow missing areas", "السماح بنقص التغطية"), False))
        self.addParameter(QgsProcessingParameterFolderDestination("OUTPUT", label("New folder", "مجلد جديد")))
        for key in ("GPKG", "JSON"):
            self.addOutput(QgsProcessingOutputFile(key, key))

    def checkParameterValues(self, parameters, context):
        ok, reason = super().checkParameterValues(parameters, context)
        if not ok:
            return ok, reason
        # Reject incompatible catalogues before entering the native algorithm run.
        # Revalidate with the full file digest in the cancellable worker.
        try:
            prepare(Path(self.parameterAsFile(parameters, "SOURCE", context)),
                    Path(self.parameterAsFile(parameters, "CATALOG", context)),
                    self.parameterAsBool(parameters, "PARTIAL", context), lambda: None, False)
        except (ValueError, OSError, KeyError, TypeError, RecursionError) as exc:
            return False, str(exc)
        return True, ""

    @monitored
    def processAlgorithm(self, parameters, context, feedback):
        dest = Path(self.parameterAsString(parameters, "OUTPUT", context))
        try:
            combine(Path(self.parameterAsFile(parameters, "SOURCE", context)),
                    Path(self.parameterAsFile(parameters, "CATALOG", context)), dest,
                    self.parameterAsBool(parameters, "PARTIAL", context), context, feedback)
        except (ValueError, OSError, KeyError, TypeError, RecursionError) as exc:
            # Release the original traceback (including native layer references)
            # before the Processing bridge takes ownership of the exception.
            error = str(exc)
        else:
            error = None
        if error is not None:
            raise QgsProcessingException(error)
        return dict(OUTPUT=str(dest), GPKG=str(dest / "data.gpkg"), JSON=str(dest / "indicators.json"))
