"""Processing adapter. Open private layers in the worker, never use the map canvas."""

import json
from pathlib import Path
from .resilience import monitored
from qgis.core import (
    QgsProcessingAlgorithm,
    QgsProcessingParameterString,
    QgsProcessingParameterCrs,
    QgsProcessingParameterFile,
    QgsProcessingParameterFolderDestination,
    QgsProcessingException,
    QgsProcessingOutputFile,
)
from .automation import Host
from .service_workflow import label, check_cancelled
from .geo_engine import run, LAYERS, PAIRS
from .geo_import import vector
from .geo_store import GeoError

TITLES = {
    "places": ("Natural Earth populated places", "التجمعات السكانية"),
    "combine": ("Reconcile two sources", "توفيق مصدرين للبيانات"),
    "match": ("Review matching entities", "مراجعة المعالم المتشابهة"),
    "hierarchy": ("Validate parent boundaries", "فحص التبعية الإدارية"),
    "local_osm": ("Import local OSM extract", "استيراد ملف محلي من خريطة الشارع"),
    "discover": ("Discover administrative coverage", "استكشاف التغطية الإدارية"),
    "boundary": ("Download administrative boundaries", "تنزيل الحدود الإدارية"),
    "osm": ("Retrieve OpenStreetMap features", "جلب معالم خريطة الشارع المفتوحة"),
    "import": ("Import local vectors", "استيراد بيانات مكانية"),
    "raster": ("Import local or provider GeoTIFF", "جلب بيانات شبكية"),
    "hydro": ("Import HydroBASINS", "استيراد الأحواض"),
    "quality": ("Assess vector quality", "فحص جودة الطبقة"),
    "spatial": ("Clip and analyse by region", "قص وتحليل حسب المنطقة"),
    "cache": ("Inspect health and manage cache", "فحص الأعطال وإدارة التخزين المحلي"),
}


class AtlasData(QgsProcessingAlgorithm):
    def __init__(self, action):
        super().__init__()
        self.action = action

    def createInstance(self):
        return AtlasData(self.action)

    def name(self):
        return "geo_" + self.action

    def displayName(self):
        return label(*TITLES[self.action])

    def groupId(self):
        return "globalatlas"

    def group(self):
        return label("Global atlas data", "بيانات الأطلس العالمي")

    def shortHelpString(self):
        return label(
            "Use a new folder. Online sources send provider requests. Use cache.offline for offline mode. See docs/phase4/architecture.md",
            "اختر مجلد جديد. المصادر الخارجية بتستخدم الإنترنت. راجع دليل الأطلس للتشغيل المحلي.",
        )

    def initAlgorithm(self, config=None):
        if self.action in PAIRS | {"local_osm", "import", "quality", "raster"}:
            self.addParameter(
                QgsProcessingParameterFile(
                    "SOURCE",
                    label("Source file", "الملف"),
                    optional=self.action == "raster",
                )
            )
        if self.action in PAIRS | {"raster"}:
            self.addParameter(
                QgsProcessingParameterFile(
                    "AREAS",
                    label(
                        "Second source or polygon zone",
                        "المصدر الثاني أو منطقة التحليل",
                    ),
                    optional=True,
                )
            )
        if self.action in LAYERS:
            self.addParameter(
                QgsProcessingParameterCrs(
                    "TARGET",
                    label(
                        "Target EPSG (optional)", "نظام الإحداثيات المستهدف (اختياري)"
                    ),
                    optional=True,
                )
            )
        defaults = {
            "boundary": dict(iso="EGY", level=1),
            "osm": dict(region="egypt", categories=["schools"]),
            "spatial": dict(operation="clip"),
        }
        self.addParameter(
            QgsProcessingParameterString(
                "OPTIONS",
                label("Options (JSON)", "الإعدادات"),
                multiLine=True,
                defaultValue=json.dumps(defaults.get(self.action, {})),
            )
        )
        self.addParameter(
            QgsProcessingParameterFolderDestination(
                "OUTPUT", label("New folder", "مجلد جديد")
            )
        )
        self.addOutput(
            QgsProcessingOutputFile(
                "METADATA", label("Quality and provenance", "الجودة والمصدر")
            )
        )
        if self.action in LAYERS or self.action == "raster":
            self.addOutput(
                QgsProcessingOutputFile(
                    "DATA", label("Primary data", "البيانات الأساسية")
                )
            )

    @monitored
    def processAlgorithm(self, parameters, context, feedback):
        def check():
            check_cancelled(feedback)

        try:
            check()
            text = self.parameterAsString(parameters, "OPTIONS", context)
            if len(text) > 32768:
                raise GeoError("Options too large")
            options = json.loads(text)
            if self.action in LAYERS and parameters.get("TARGET"):
                auth = self.parameterAsCrs(parameters, "TARGET", context).authid()
                if not auth.startswith("EPSG:") or not auth[5:].isdigit():
                    raise GeoError("Select an EPSG CRS")
                target = int(auth[5:])
                if options.get("target_epsg", target) != target:
                    raise GeoError("Conflicting target CRS")
                options["target_epsg"] = target
            dest = Path(self.parameterAsString(parameters, "OUTPUT", context))
            args = {}
            if self.action in PAIRS | {"local_osm", "import", "quality", "raster"}:
                source = self.parameterAsFile(parameters, "SOURCE", context)
                if source:
                    args["source"] = Path(source)
            if self.action == "raster" and self.parameterAsFile(
                parameters, "AREAS", context
            ):
                args["areas"] = Path(self.parameterAsFile(parameters, "AREAS", context))
            if self.action in PAIRS:
                mask = self.parameterAsFile(parameters, "AREAS", context)
                args = dict(
                    layer=vector(args["source"], {}, check),
                    areas=vector(
                        Path(mask),
                        {},
                        check,
                    )
                    if mask
                    else None,
                )
            host = Host(context, feedback)
            host.atlas_progress = True
            run(host, self.action, dest, options, check, **args)
            result = dict(OUTPUT=str(dest), METADATA=str(dest / "metadata.json"))
            if self.action in LAYERS or self.action == "raster":
                result["DATA"] = str(
                    dest / ("data.tif" if self.action == "raster" else "data.gpkg")
                )
            return result
        except QgsProcessingException:
            raise
        except (GeoError, FileExistsError) as exc:
            raise QgsProcessingException(
                label(
                    "Output exists" if isinstance(exc, FileExistsError) else str(exc),
                    "راجع المدخلات ومجلد النتائج",
                )
            ) from None
        except Exception:
            raise QgsProcessingException(
                label(
                    "Check options, source data and disk access",
                    "راجع الإعدادات والملف ومساحة التخزين",
                )
            ) from None
