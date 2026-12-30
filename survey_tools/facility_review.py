"""Batchable point review for the global atlas."""

import json
from collections import Counter
from pathlib import Path

from qgis.core import (
    NULL,
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsPointXY,
    QgsProcessing,
    QgsProcessingAlgorithm,
    QgsProcessingException,
    QgsProcessingOutputFile,
    QgsProcessingParameterBoolean,
    QgsProcessingParameterEnum,
    QgsProcessingParameterFolderDestination,
    QgsProcessingParameterMultipleLayers,
    QgsProcessingParameterString,
)

from .facility_ai import Centroids, reconcile
from .facility_counts import FILES, inventory_points
from .facility_sources import discover, hot_url, osm_sites, site
from .geo_store import Cache
from .health_data import ISO, retrieve
from .pages import collection
from .resilience import monitored
from .service_workflow import check_cancelled, label


def read_points(layer, context, check):
    if not layer.crs().isValid() or not {"uid", "provider", "name"} <= set(
        layer.fields().names()
    ):
        raise QgsProcessingException("Expected CRS and uid, provider, name")
    tr = QgsCoordinateTransform(
        layer.crs(),
        QgsCoordinateReferenceSystem("EPSG:4326"),
        context.transformContext(),
    )
    tr.setAllowFallbackTransforms(False)
    for f in layer.getFeatures():
        check()

        def field(k, f=f):
            return str(f[k]).strip() if k in f.fields().names() and f[k] != NULL else ""

        g = f.geometry()
        if g.isEmpty() or g.isMultipart() or not field("provider"):
            raise QgsProcessingException("Expected single points and nonempty provider")
        p = tr.transform(QgsPointXY(g.asPoint()))
        row = site(
            field("uid"),
            field("name"),
            field("category").casefold() or "unknown",
            p.x(),
            p.y(),
            field("provider"),
        )
        if len(field("name")) > 250:
            raise QgsProcessingException("Use names of up to 250 characters")
        row.update(address=field("address"), postcode=field("postcode"))
        if field("ownership"):
            row["ownership"] = field("ownership").casefold()
        yield row


class FacilityReview(QgsProcessingAlgorithm):
    def name(self):
        return "facility_review"

    def displayName(self):
        return label(
            "Classify and reconcile facilities", "تصنيف المنشآت ومطابقة المصادر"
        )

    def groupId(self):
        return "globalatlas"

    def group(self):
        return label("Global atlas data", "بيانات الأطلس العالمي")

    def createInstance(self):
        return FacilityReview()

    def shortHelpString(self):
        return label(
            "Use layers with globally unique uid, provider, name and optional category. Local name model suggests types for unknowns. Review evidence before use. Online modes request only the country catalogue.",
            "استخدم طبقات نقاط بحقول uid فريد وprovider وname وحقل category اختياري. النموذج المحلي يقترح النوع المجهول للمراجعة. التنزيل يرسل طلبات على مستوى الدولة فقط.",
        )

    def initAlgorithm(self, config=None):
        add = self.addParameter
        add(
            QgsProcessingParameterMultipleLayers(
                "POINTS",
                label("Point layers", "طبقات النقاط"),
                QgsProcessing.TypeVectorPoint,
                optional=True,
            )
        )
        add(
            QgsProcessingParameterEnum(
                "MODE",
                label("Additional sources", "مصادر إضافية"),
                options=[
                    label("None", "بدون"),
                    label("Health catalogues", "سجلات الصحة"),
                    "OSM HOT Education",
                    "OSM + HDX (ETH, DJI, LKA, ZAF, HND, MEX, BRA)",
                    label(
                        "Bahrain government + OSM health and education",
                        "سجلات البحرين الحكومية وخرائط الصحة والتعليم",
                    ),
                ],
                defaultValue=0,
            )
        )
        add(
            QgsProcessingParameterString(
                "ISO",
                label("Country ISO3 for downloads", "رمز الدولة للتنزيل"),
                optional=True,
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
        for k in ("SITES", "JSON"):
            self.addOutput(QgsProcessingOutputFile(k, k))

    @monitored
    def processAlgorithm(self, parameters, context, feedback):
        def check():
            check_cancelled(feedback)

        dest = Path(self.parameterAsString(parameters, "OUTPUT", context))
        mode = self.parameterAsEnum(parameters, "MODE", context)
        iso = self.parameterAsString(parameters, "ISO", context).strip().upper()
        if dest.exists() or (mode and iso not in ISO):
            raise QgsProcessingException("Choose a new folder and valid download ISO3")
        rows = []
        report = {
            "model": "multilingual-centroid-v2",
            "official_totals": False,
            "failures": [],
            "receipts": {},
        }
        if mode:
            cache = Cache(
                offline=self.parameterAsBool(parameters, "OFFLINE", context),
                download_mb=100,
                retries=1,
            )
            report["country"] = iso
            if mode == 3 and iso not in FILES:
                raise QgsProcessingException("Unsupported HDX inventory")
            if mode == 4:
                from .service_feeds import feeds

                if iso != "BHR":
                    raise QgsProcessingException("Use BHR for this inventory")
                for tag, code, routes in feeds():
                    if code != "BHR":
                        continue
                    points, receipt = retrieve(cache, routes, report["failures"], check)
                    if receipt:
                        report["receipts"][tag] = receipt
                        rows.extend(points)
                if not rows:
                    raise QgsProcessingException("Bahrain registry unavailable")
                for edu in (True, False):
                    url = hot_url(iso)
                    if edu:
                        url = url.replace("health_facilities", "education_facilities")
                    points, receipt = retrieve(
                        cache,
                        [
                            (
                                url,
                                "zip",
                                lambda p, e=edu: osm_sites(
                                    p, "BHR", False, check, education=e
                                ),
                            )
                        ],
                        report["failures"],
                        check,
                    )
                    if receipt:
                        report["receipts"]["HOT education" if edu else "HOT health"] = (
                            receipt
                        )
                        rows.extend(points)
            elif mode == 1 or (mode == 3 and iso == "ETH"):
                rows, audit = discover(cache, iso, True, check)
                report.update(receipts=audit["receipts"], failures=audit["failures"])
            else:
                url = hot_url(iso).replace("health_facilities", "education_facilities")
                rows, receipt = retrieve(
                    cache,
                    [
                        (
                            url,
                            "zip",
                            lambda p: osm_sites(p, iso, False, check, education=True),
                        )
                    ],
                    report["failures"],
                    check,
                )
                report["receipts"]["OSM HOT Education"] = receipt
            if not rows:
                raise QgsProcessingException("Requested catalogue unavailable")
            if mode == 3:
                extra = inventory_points(cache, iso, check, report)
                if not extra:
                    raise QgsProcessingException(
                        "HDX catalogue unavailable or exceeds budget"
                    )
                rows.extend(extra)
            if report["failures"]:
                feedback.pushWarning("Partial catalogue. Inspect review.json")
        for layer in self.parameterAsLayerList(parameters, "POINTS", context):
            for row in read_points(layer, context, check):
                rows.append(row)
                if len(rows) > 100000:
                    raise QgsProcessingException("Split input into batches")
        if not 1 <= len(rows) <= 100000:
            raise QgsProcessingException("Use 1–100000 points")
        feedback.setProgress(25)
        review = []
        kept, merged = reconcile(rows, check, review)
        model = Centroids(rows, check)
        counts = Counter()
        feedback.setProgress(65)
        with collection(dest, check) as stage:
            with (stage / "sites.geojson").open("w", encoding="utf8") as out:
                out.write('{"type":"FeatureCollection","features":[')
                for i, s in enumerate(kept):
                    check()
                    props = dict(s)
                    if s["category"] == "unknown":
                        prediction = model.predict(s["name"])
                        props.update(prediction or {})
                        props["decision"] = "suggested" if prediction else "abstained"
                    else:
                        props["decision"] = "declared"
                    counts[props["decision"]] += 1
                    if i:
                        out.write(",")
                    json.dump(
                        {
                            "type": "Feature",
                            "properties": props,
                            "geometry": {
                                "type": "Point",
                                "coordinates": [s["lon"], s["lat"]],
                            },
                        },
                        out,
                        allow_nan=False,
                    )
                out.write("]}")
            report.update(
                inputs=len(rows),
                retained=len(kept),
                support=model.support,
                decisions=counts,
                merged=merged,
                review=review,
            )
            (stage / "review.json").write_text(
                json.dumps(report, indent=2, allow_nan=False), encoding="utf8"
            )
        feedback.setProgress(100)
        return {
            "OUTPUT": str(dest),
            "SITES": str(dest / "sites.geojson"),
            "JSON": str(dest / "review.json"),
        }
