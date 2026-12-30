"""QGIS Processing tool for reusable facility point screening."""

import json
import re
from collections import Counter
from datetime import date
from pathlib import Path

from qgis.core import (
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsPointXY,
    QgsProcessing,
    QgsProcessingAlgorithm,
    QgsProcessingException,
    QgsProcessingOutputFile,
    QgsProcessingParameterBoolean,
    QgsProcessingParameterEnum,
    QgsProcessingParameterFeatureSource,
    QgsProcessingParameterFolderDestination,
    QgsProcessingParameterNumber,
    QgsProcessingParameterString,
)

from . import dynamic_world, earth_engine_cloud, geo_store
from .health_validation import satellite
from .pages import collection
from .resilience import monitored
from .service_workflow import check_cancelled, label


class FacilitySatellite(QgsProcessingAlgorithm):
    def name(self):
        return "facility_satellite"

    def displayName(self):
        return label(
            "Check facility points with satellite data",
            "فحص مواقع المنشآت ببيانات الأقمار الصناعية",
        )

    def groupId(self):
        return "globalatlas"

    def group(self):
        return label("Global atlas data", "بيانات الأطلس العالمي")

    def createInstance(self):
        return FacilitySatellite()

    def shortHelpString(self):
        return label(
            "Use a single-point layer such as sites.geojson. Earth Engine modes send coordinates and temporary indices to Google. WorldCover 2021 is a separate land-cover check. Optional Sentinel-2 sends a 0.1 degree cell to Earth Search and downloads up to two scenes (up to 420 MiB per file). No layer proves facility type or operation.",
            "اختر طبقة نقاط مثل sites.geojson. أوضاع Earth Engine ترسل الإحداثيات وفهارس مؤقتة إلى Google. خيار Sentinel-2 يرسل مربع عُشر درجة وقد ينزل مشهدين بحد 420 ميجابايت لكل ملف. فحص الغطاء الأرضي لا يثبت نوع المنشأة أو تشغيلها.",
        )

    def initAlgorithm(self, config=None):
        add = self.addParameter
        add(
            QgsProcessingParameterFeatureSource(
                "POINTS",
                label("Facility points", "نقاط المنشآت"),
                [QgsProcessing.TypeVectorPoint],
            )
        )
        add(
            QgsProcessingParameterEnum(
                "MODE",
                label("Source", "المصدر"),
                options=[
                    "ESA WorldCover 2021",
                    "Google Earth Engine · Dynamic World",
                    "Google Earth Engine + ESA WorldCover fallback",
                ],
                defaultValue=0,
            )
        )
        add(
            QgsProcessingParameterString(
                "PROJECT",
                label("Google Cloud project", "مشروع Google Cloud"),
                optional=True,
            )
        )
        for key, title, ar, default, lo, hi in (
            (
                "YEAR",
                "Latest complete year to compare",
                "آخر سنة كاملة للمقارنة",
                date.today().year - 1,
                2017,
                date.today().year - 1,
            ),
            (
                "MIN_IMAGES",
                "Minimum observations per year",
                "أقل عدد مشاهدات لكل سنة",
                3,
                1,
                365,
            ),
            (
                "BATCHES",
                "Maximum Earth Engine requests",
                "حد دفعات Earth Engine",
                20,
                1,
                500,
            ),
            (
                "TILE_LIMIT",
                "Maximum ESA tiles (up to 180 MiB each)",
                "حد بلاطات ESA حتى 180 ميجابايت لكل بلاطة",
                3,
                1,
                100,
            ),
        ):
            add(
                QgsProcessingParameterNumber(
                    key,
                    label(title, ar),
                    type=QgsProcessingParameterNumber.Integer,
                    defaultValue=default,
                    minValue=lo,
                    maxValue=hi,
                )
            )
        add(
            QgsProcessingParameterBoolean(
                "OFFLINE", label("Cache only", "دون إنترنت"), False
            )
        )
        add(
            QgsProcessingParameterFolderDestination(
                "OUTPUT", label("New folder", "مجلد جديد")
            )
        )
        add(
            QgsProcessingParameterBoolean(
                "OPTICAL",
                label(
                    "Include Sentinel-2 RGB chips (one 0.1° cell, up to 500 points)",
                    "صور Sentinel-2 الملونة (مربع عُشر درجة، حتى 500 نقطة)",
                ),
                False,
            )
        )
        for name in ("SITES", "JSON"):
            self.addOutput(QgsProcessingOutputFile(name, name))

    @monitored
    def processAlgorithm(self, parameters, context, feedback):
        def check():
            check_cancelled(feedback)

        def integer(k):
            return self.parameterAsInt(parameters, k, context)

        mode = self.parameterAsEnum(parameters, "MODE", context)
        project = self.parameterAsString(parameters, "PROJECT", context).strip()
        offline = self.parameterAsBool(parameters, "OFFLINE", context)
        dest = Path(self.parameterAsString(parameters, "OUTPUT", context))
        src = self.parameterAsSource(parameters, "POINTS", context)
        if dest.exists() or not src or not src.sourceCrs().isValid():
            raise QgsProcessingException(
                "Choose a point layer with CRS and a new output folder"
            )
        if (
            mode
            and not offline
            and not re.fullmatch("[a-z][a-z0-9-]{4,28}[a-z0-9]", project)
        ):
            raise QgsProcessingException("Choose a valid Earth Engine project ID")
        transform = QgsCoordinateTransform(
            src.sourceCrs(),
            QgsCoordinateReferenceSystem("EPSG:4326"),
            context.transformContext(),
        )
        transform.setAllowFallbackTransforms(False)
        points = []
        ids = []
        uids = []
        for feature in src.getFeatures():
            check()
            g = feature.geometry()
            if g.isEmpty() or g.isMultipart() or len(points) >= 50000:
                raise QgsProcessingException("Use 1–50000 single points")
            p = transform.transform(QgsPointXY(g.asPoint()))
            if not -180 <= p.x() <= 180 or not -90 <= p.y() <= 90:
                raise QgsProcessingException("Invalid location")
            points.append((p.x(), p.y()))
            ids.append(feature.id())
            uids.append(str(feature["uid"]) if "uid" in feature.fields().names() else None)
        if not points:
            raise QgsProcessingException("No points")
        from .sentinel_review import screen, search_url

        optical = self.parameterAsBool(parameters, "OPTICAL", context)
        if optical:
            search_url(points)
        feedback.setProgress(10)
        audit = {
            "features": len(points),
            "distinct_locations": len(set(points)),
            "scope": "Land cover only. No facility type, operation or official totals inferred.",
            "offline": offline,
        }
        samples = {}
        if mode:

            def connect():
                ee = earth_engine_cloud.sdk()
                ee.Initialize(project=project)
                return ee

            if not earth_engine_cloud._LOCK.acquire(blocking=False):
                raise QgsProcessingException("Another Earth Engine job is running")
            try:
                samples, report = dynamic_world.run(
                    points,
                    integer("YEAR"),
                    geo_store.default_root().parent / "dynamic-world-v1",
                    connect,
                    check,
                    integer("BATCHES"),
                    offline,
                )
            finally:
                earth_engine_cloud._LOCK.release()
            audit["dynamic_world"] = report
            audit["dynamic_world"]["credit"] = (
                "Dynamic World V1, Google and WRI, CC BY 4.0"
            )
            if report["failed"] or report["skipped"]:
                feedback.pushWarning(
                    label(
                        "Incomplete Earth Engine batches. Check authentication, cache and request budget.",
                        "دفعات Earth Engine غير مكتملة. راجع المصادقة والكاش وحد الطلبات.",
                    )
                )
        feedback.setProgress(60)
        minimum = integer("MIN_IMAGES")
        audit["minimum_images"] = minimum
        pending = sorted(
            {p for p in points if samples.get(p, {}).get("current_n", 0) < minimum}
        )
        cover = {}
        if mode != 1 and pending:
            audit["worldcover"] = satellite(
                geo_store.Cache(offline=offline, download_mb=180, retries=1),
                pending,
                check,
                integer("TILE_LIMIT"),
                samples=cover,
            )
        counts = Counter()
        with collection(dest, check) as stage:
            chips = {}
            if optical:
                chips, audit["sentinel"] = screen(
                    geo_store.Cache(offline=offline, download_mb=420, retries=1),
                    points,
                    stage,
                    check,
                )
                if len(chips) < len(points):
                    feedback.pushWarning(
                        label(
                            "Missing or obscured imagery. Check evidence.json",
                            "صور ناقصة أو محجوبة. راجع التقرير",
                        )
                    )
            with (stage / "screened.geojson").open("w", encoding="utf-8") as out:
                out.write('{"type":"FeatureCollection","features":[')
                for i, p in enumerate(points):
                    check()
                    v = samples.get(p, {})
                    current = (
                        v.get("current") if v.get("current_n", 0) >= minimum else None
                    )
                    prior = v.get("prior") if v.get("prior_n", 0) >= minimum else None
                    delta = (
                        current - prior
                        if current is not None and prior is not None
                        else None
                    )
                    source = (
                        "dynamic_world"
                        if current is not None
                        else "worldcover_2021"
                        if p in cover
                        else "missing"
                    )
                    counts[source] += 1
                    props = {
                        "source_fid": ids[i],
                        "source": source,
                        "esa_class": cover.get(p),
                        "dw_year": integer("YEAR") if mode else None,
                        "dw_mean": current,
                        "dw_previous": prior,
                        "dw_n": v.get("current_n"),
                        "dw_previous_n": v.get("prior_n"),
                        "dw_change": delta,
                    }
                    if uids[i] is not None:
                        props["source_uid"]=uids[i]
                    if optical:
                        props.update(chips.get(i, {"rgb_file": None}))
                    if i:
                        out.write(",")
                    json.dump(
                        {
                            "type": "Feature",
                            "geometry": {"type": "Point", "coordinates": p},
                            "properties": props,
                        },
                        out,
                        allow_nan=False,
                    )
                out.write("]}")
            audit["by_source"] = dict(counts)
            if counts["missing"]:
                feedback.pushWarning(
                    label(
                        "Missing evidence retained as null",
                        "القيم غير المتاحة محفوظة كقيم مفقودة",
                    )
                )
            (stage / "evidence.json").write_text(
                json.dumps(audit, indent=2, allow_nan=False), encoding="utf-8"
            )
        feedback.setProgress(100)
        return {
            "OUTPUT": str(dest),
            "SITES": str(dest / "screened.geojson"),
            "JSON": str(dest / "evidence.json"),
        }
