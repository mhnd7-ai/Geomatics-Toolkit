"""Audited regional indicators and editable QGIS maps, Phase 4C.4."""
import json
import math
import re
import unicodedata
from tempfile import TemporaryDirectory
from fractions import Fraction
from pathlib import Path

from qgis.PyQt.QtCore import QMetaType
from .resilience import monitored
from qgis.core import (
    NULL, QgsGeometry, QgsDistanceArea, QgsFeatureRequest, QgsField, QgsProcessingAlgorithm,
    QgsProcessingException, QgsProcessingOutputFile, QgsProcessingParameterEnum,
    QgsProcessingParameterFile, QgsProcessingParameterFolderDestination,
    QgsProcessingParameterNumber, QgsProcessingParameterString, QgsSpatialIndex,
    QgsVariantUtils, QgsWkbTypes, edit,
)

from . import choropleth
from .community import check_new_fields
from .geo_credits import manifest
from .geo_import import save, vector
from .geo_store import GeoError, filehash
from .pages import collection
from .service_workflow import check_cancelled, label
from .thematic import plan, read
from .globe_prepare import PARTIAL_FIELD
from .thematic_render import preview

METRICS = ("svc_10k", "pop_km2", "svc_km2", "svc_capita", "low_cover", "wp_fraction", "svc_gap")
UNITS = ("services/10000 people", "people/km²", "services/km²", "services/person", "flag", "valid fraction (0-1)", "additional services")


def assign(areas, points, check, context, options):
    """Count only uniquely interior points. Never allocate ties by feature order."""
    if points.crs() != areas.crs() or QgsWkbTypes.flatType(points.wkbType()) != QgsWkbTypes.Point:
        raise GeoError("Prepare single service points in the same CRS as the polygons")
    from .service_duplicates import detect
    omitted, pending, audit = detect(points, context, check, options)
    index = QgsSpatialIndex(flags=QgsSpatialIndex.FlagStoreFeatureGeometries)
    counts, review = {}, set()
    for area in areas.getFeatures():
        check()
        if not index.addFeature(area):
            raise GeoError("Cannot index region")
        counts[area.id()] = 0
    # Engines borrow the polygon. Retain its owner and prepare only visited areas.
    prepared = {}
    def engine(fid):
        if fid not in prepared:
            polygon = index.geometry(fid)
            predicate = QgsGeometry.createGeometryEngine(polygon.constGet())
            predicate.prepareGeometry()
            prepared[fid] = (polygon, predicate)
        return prepared[fid][1]

    stats = dict(assigned=0, outside=0, ambiguous=0)
    for point in points.getFeatures(QgsFeatureRequest().setNoAttributes()):
        check()
        if point.id() in omitted:
            continue
        geom = point.geometry()
        hits = []
        for fid in index.intersects(geom.boundingBox()):
            check()
            if engine(fid).intersects(geom.constGet()):
                hits.append(fid)
        if point.id() in pending:
            review.update(hits)
        if not hits:
            stats["outside"] += 1
        elif len(hits) == 1 and engine(hits[0]).contains(geom.constGet()):
            counts[hits[0]] += 1
            stats["assigned"] += 1
        else:
            stats["ambiguous"] += 1
            review.update(hits)
    return counts, review, stats, audit


def quantity(value, integer=False):
    if QgsVariantUtils.isNull(value):
        return None
    if not math.isfinite(value) or value < 0 or (integer and (int(value) != value or value >= 2**63)):
        raise GeoError("Invalid population or service count / قيمة سكان أو عدد خدمات غير صالح")
    return int(value) if integer else value


def validate_quantity_field(layer, name):
    index = layer.fields().indexOf(name)
    if index < 0 or not layer.fields().at(index).isNumeric():
        raise GeoError("Expected an existing numeric field / اختر حقلاً رقميًا موجودًا")
    clean = unicodedata.normalize("NFKC", name)
    clean = re.sub(r"([a-z])([A-Z])", r"\1_\2", clean).casefold()
    parts = re.split(r"[\W_]+", clean)
    ids = {"id", "fid", "objectid", "oid", "gid", "uuid", "geoid", "code", "pcode",
           "identifier", "كود", "الكود", "معرف", "المعرف", "رمز", "الرمز"}
    if (index in layer.primaryKeyAttributes() or name == PARTIAL_FIELD
            or ids.intersection(parts)
            or re.fullmatch(r"(?:adm|admin)\d*|(?:adm|admin|region|district|province|atlas|service|population)\d*(?:code|pcode|fid|id)", clean.strip("_"))
            or clean.strip("_") in {"region", "district", "province", "governorate", "iso", "iso3"}):
        raise GeoError(f"{name}: choose a quantity, not an identifier / اختر حقل قيم وليس كودًا أو معرّفًا")


def service_requirement(pop, multiplier, raster):
    """Keep exact decimals for supplied data. Bound raster noise in service units."""
    raw = Fraction(str(pop)) * multiplier
    if raster and raw <= 2**53:
        nearest = round(raw)
        if nearest > 0:
            tolerance = min(8 * math.ulp(nearest), 1e-9)
            if abs(raw - nearest) <= tolerance:
                return Fraction(nearest)
    return raw


def calculate(areas, population, count, points, threshold, transform, check, grid=None, coverage=False, matching=None, census=None, region_key=None):
    if int(areas.geometryType()) != 2 or not math.isfinite(threshold) or threshold <= 0:
        raise GeoError("Choose polygons and a positive threshold / اختر مضلعات وحدًا موجبًا")
    for name in filter(None, (population, count)):
        validate_quantity_field(areas, name)
    if population and population == count:
        raise GeoError("Choose distinct population and service fields")
    names = ["area_km2", "pop_km2", "svc_capita", "svc_10k", "svc_km2", "low_cover", "needs_review"]
    if census is not None:
        names.append("census_total")
    has_services = bool(count or points is not None)
    if has_services:
        names.extend(["svc_target", "svc_gap"])
    multiplier = Fraction(str(threshold)) / 10000
    if not count:
        names.append("service_count")
    if grid:
        names.extend(["wp_total", "wp_observed", "wp_fraction"])
    check_new_fields(areas, names, label)
    measure = QgsDistanceArea()
    measure.setSourceCrs(areas.crs(), transform)
    if not measure.setEllipsoid("WGS84"):
        raise GeoError("WGS84 unavailable")
    result = areas.materialize(QgsFeatureRequest())
    counts, review, assignment, audit = ({}, set(), None, None) if not points else assign(
        result, points, check, transform, matching or {})
    totals = dict(low=0, adequate=0, unknown=0, review=0)
    partial_count = 0
    with edit(result):
        for name in names:
            kind = QMetaType.Type.Double
            if name in ("service_count", "svc_gap", "svc_target"):
                kind = QMetaType.Type.LongLong
            elif name in ("low_cover", "needs_review"):
                kind = QMetaType.Type.Int
            if not result.addAttribute(QgsField(name, kind)):
                raise GeoError("Cannot add " + name)
        for f in result.getFeatures():
            check()
            area = measure.measureArea(f.geometry()) / 1e6
            if not math.isfinite(area) or area <= 0:
                raise GeoError("Invalid ellipsoidal area")
            status = 0 if coverage else f[PARTIAL_FIELD]
            if QgsVariantUtils.isNull(status) or status not in (0, 1):
                raise GeoError("Invalid polygon clipping status / حالة القص غير صالحة")
            partial = bool(status)
            partial_count += int(partial)
            if grid:
                pop, observed, fraction = grid.estimate(f.geometry(), check)
            elif census is not None:
                pop = None if partial else census[str(f[region_key])]
            else:
                pop = None if partial else quantity(f[population])
            unsafe = f.id() in review or (partial and (not grid or bool(count)))
            flagged = unsafe or bool(grid and pop is None)
            totals["review"] += int(flagged)
            services = None if unsafe else (quantity(f[count], True) if count else counts.get(f.id()))
            if partial:
                # Suppress inherited totals only on the derived copy.
                for field in (population, count):
                    if field and not result.changeAttributeValue(f.id(), result.fields().indexOf(field), NULL):
                        raise GeoError("Cannot mask unverified totals")
            rate = services / pop if pop and services is not None else None
            per10k = services * 10000 / pop if rate is not None else None
            target = gap = low = None
            if has_services and pop:
                requirement = service_requirement(pop, multiplier, grid is not None)
                target = math.ceil(requirement)
                if target > 2**53 - 1:
                    raise GeoError("Service target exceeds exact map range / الحد المطلوب كبير جدًا")
                if services is not None:
                    if grid is not None and requirement == services:
                        per10k = threshold
                        rate = threshold / 10000
                    gap = max(0, target - int(services))
                    low = int(gap > 0)
            totals["unknown" if low is None else "low" if low else "adequate"] += 1
            values = [area, pop / area if pop is not None else None, rate, per10k,
                      services / area if services is not None else None, low, int(flagged)]
            if census is not None:
                values.append(pop)
            if has_services:
                values.extend([target, gap])
            if not count:
                values.append(services)
            if grid:
                values.extend([pop, observed, fraction])
            for name, value in zip(names, values):
                if value is not None and not math.isfinite(value):
                    raise GeoError("Indicator outside numeric range")
                if not result.changeAttributeValue(f.id(), result.fields().indexOf(name),
                                                   NULL if value is None else value):
                    raise GeoError("Cannot write " + name)
    return result, totals, assignment, partial_count, audit


def export(areas, population, count, points, threshold, metric, dest, transform, check, worldpop=None, matching=None, census_path=None, region_key=None, count_grid=None, provider=0, workspace=None):
    egyptian = provider == 3
    raster = worldpop or count_grid or provider in (1, 2)
    if sum(map(bool, (population, worldpop, census_path, count_grid, provider))) != 1:
        raise GeoError("Choose one population source: field, WorldPop, count grid or CSV / اختر مصدر سكان واحدًا")
    if metric == "wp_fraction" and not raster:
        raise GeoError("Coverage requires a population raster / اختر شبكة سكان")
    density_only = (raster or census_path or egyptian) and metric in ("pop_km2", "wp_fraction") and not count and not points
    if (not density_only and bool(count) == bool(points)) or metric not in METRICS or dest.exists():
        raise GeoError("Select either service points or a count field and a new folder")
    inputs = [areas] + ([points] if points else [])
    reports = [plan(path, check=check) for path in inputs]
    if reports[0]["selected"] != "boundaries" or (points and (
            reports[1]["selected"] != "points" or reports[1]["regions"] != reports[0]["regions"])):
        raise GeoError("Expected polygons and matching service coverage")
    layers = [vector(path, {}, check) for path in inputs]
    grid = None
    census = None
    if census_path:
        from .census_table import census_table
        census, provenance = census_table(census_path, layers[0], region_key or "code", check)
    coverage = bool((raster or census_path or egyptian) and areas.parent.name == "coverage")
    if egyptian:
        from .census_table import egypt
        if coverage and any(str(r[2]) != "1" for r in reports[0]["regions"]):
            raise GeoError("CAPMAS requires governorates")
        census, provenance = egypt(layers[0], region_key or "code", reports[0]["regions"], check)
    if count_grid or provider in (1, 2):
        from .population_sources import assemble, download
        if provider:
            entries = download(layers[0], provider, workspace, transform, check)
        elif count_grid.is_dir():
            entries = [(p, None, None) for p in sorted(count_grid.iterdir()) if p.suffix.lower() == ".tif"]
        else:
            entries = [(count_grid, None, None)]
        grid, receipts = assemble(entries, layers[0].crs(), transform, check)
        inputs.extend(item[0] for item in entries)
        reports.extend(receipts)
    if worldpop:
        from .worldpop_zones import PopulationGrid
        inputs.append(worldpop)
        reports.append(plan(worldpop, check=check))
        grid = PopulationGrid(worldpop, reports[-1], reports[0]["regions"], layers[0].crs(), transform)
    if not coverage and (read(areas.parent / "metadata.json").get("clip_status_field") != PARTIAL_FIELD
            or layers[0].fields().indexOf(PARTIAL_FIELD) < 0):
        raise GeoError("Rebuild 4B polygons from original data to verify clipping / أعد تجهيز المضلعات من المصدر الأصلي للتحقق من القص")
    result, totals, assignment, partial_count, audit = calculate(layers[0], population, count,
        layers[1] if points else None, threshold, transform, check, grid, coverage, matching, census, region_key or "code")
    del layers
    report = dict(schema="population-services/1", regions=reports[0]["regions"],
                  input_hashes=[r["sha256"] for r in reports], population=population or ("census_total" if census is not None else "wp_total"),
                  services=None if density_only else (count or "service_count"), threshold_per_10000=None if density_only else threshold,
                  coverage=totals, assignment=assignment, ellipsoid="WGS84",
                  metric=metric, unit=UNITS[METRICS.index(metric)], **manifest(reports))
    if census_path:
        report["census"] = provenance
        report["input_hashes"].append(provenance["sha256"])
        if "url" in provenance:
            report["sources"].append(dict(name=provenance["source"], url=provenance["url"],
                                          dataset="CENSUS2010POP", version="NST-EST2019-ALLDATA"))
            report["warnings"].append("Check US state FIPS and 2010 boundaries / راجع أكواد وحدود الولايات لعام 2010")
    if egyptian:
        report["census"] = provenance
        report["sources"].append(dict(name="CAPMAS", url=provenance["url"], dataset="Census", version="2017"))
        report["warnings"].append("Verify 2017 governorate boundaries / راجع حدود المحافظات لعام 2017")
    report["partial_polygons"] = partial_count
    if not density_only:
        report["service_gap"] = dict(target="ceil(population * threshold_per_10000 / 10000)",
                                     gap="max(0, svc_target - services)", unit="additional services",
                                     rounding=("snap positive integer within min(8 ULP, 1e-9) before ceiling"
                                               if raster else "exact decimal ceiling"))
    if audit is not None:
        report["duplicates"] = {k: v for k, v in audit.items()
                                if k not in ("examples", "review_fids", "excluded_fids")}
        if audit["counted_once"]:
            report["warnings"].append("Repeated records counted once / حُسبت السجلات المتطابقة مرة واحدة")
        if audit["review_pairs"]:
            report["warnings"].append("Possible duplicates: inspect duplicates.json / راجع التكرارات المحتملة")
    if grid:
        report["worldpop" if worldpop else "count_grid"] = grid.info
        if not worldpop:
            if count_grid:
                report["warnings"].append("Verify local grid provenance / تحقق من مصدر الشبكة المحلية")
            if grid.info["nodata"] is None:
                report["warnings"].append("No NoData sentinel. Zeros treated as counts / الصفر قيمة فعلية وفق الملف")
            if grid.info["projection"]:
                report["warnings"].append("Projected population / إسقاط سكاني")
        report["warnings"].append("Estimated uniform distribution within each cell / توزيع تقديري داخل الخلية")
        if grid.info["incomplete"]:
            report["warnings"].append("Incomplete population grid coverage: totals withheld / تغطية غير مكتملة، حُجبت المجاميع")
        if partial_count and count:
            report["warnings"].append("Clipped service totals withheld / حُجبت أعداد الخدمات المقصوصة")
        del grid
    elif partial_count:
        report["warnings"].append("Partial polygons: totals and indicators withheld / حُجبت المجاميع والمؤشرات للأجزاء المقصوصة")
    if assignment and assignment["ambiguous"]:
        report["warnings"].append("Ambiguous service assignments / راجع الخدمات على الحدود")
    with collection(dest, check) as stage:
        save(result, stage, {}, report, transform, check)
        del result
        layer = vector(stage / "data.gpkg", {}, check)
        try:
            valid = []
            for f in layer.getFeatures():
                check()
                if not QgsVariantUtils.isNull(f[metric]):
                    valid.append(f[metric])
            if metric == "low_cover" or not valid:
                from qgis.core import QgsCategorizedSymbolRenderer, QgsRendererCategory, QgsFillSymbol
                items = [(None, "Unknown / غير معروف", "#bdbdbd")]
                if metric == "low_cover":
                    items = [(0, "Meets threshold / يحقق الحد", "#007f80"),
                             (1, "Below threshold / أقل من الحد", "#c44e16")] + items
                legend = [dict(label=title, color=ink, count=valid.count(key) if key is not None
                               else layer.featureCount() - len(valid)) for key, title, ink in items]
                layer.setRenderer(QgsCategorizedSymbolRenderer(metric, [
                    QgsRendererCategory(key, QgsFillSymbol.createSimple(dict(color=ink)), title)
                    for key, title, ink in items]))
                fit = None
            else:
                fit, legend, info = choropleth.style(layer, metric, dict(method="quantile", classes=5),
                    dict(role="rate", unit=report["unit"], denominator=1, credit="Derived"), check)
                report["classification"] = info
                report["warnings"].extend(fit.warnings)
            report["legend"] = legend
            preview(layer, None, stage / "preview.png", check)
            qml = str(stage / "style.qml")
            if not layer.saveNamedStyle(qml)[1] or not layer.loadNamedStyle(qml)[1]:
                raise GeoError("Cannot round-trip style")
            if fit:
                choropleth.verify(layer, metric, fit, legend, check)
        finally:
            del layer
        if census_path and filehash(census_path, check) != provenance["sha256"]:
            raise GeoError("Census changed during analysis")
        for path, receipt in zip(inputs, reports):
            if filehash(path, check) != receipt["sha256"]:
                raise GeoError("Input changed during analysis")
        report["hashes"] = {name: filehash(stage / name, check)
                            for name in ("data.gpkg", "style.qml", "preview.png")}
        if audit is not None:
            audit["point_sha256"] = reports[1]["sha256"]
            review_path = stage / "duplicates.json"
            review_path.write_text(json.dumps(audit, ensure_ascii=False, allow_nan=False, indent=2), encoding="utf8")
            report["hashes"][review_path.name] = filehash(review_path, check)
        (stage / "map.json").write_text(json.dumps(report, ensure_ascii=False, allow_nan=False,
                                                    indent=2), encoding="utf8")
    return report


class PopulationServices(QgsProcessingAlgorithm):
    def name(self):
        return "population_services"

    def displayName(self):
        return label("Population and service coverage maps", "خرائط السكان وتغطية الخدمات")

    def groupId(self):
        return "globalatlas"

    def group(self):
        return label("Global atlas data", "بيانات الأطلس العالمي")

    def createInstance(self):
        return PopulationServices()

    def shortHelpString(self):
        return label("Use audited 4B polygons with population and either a count field or matching "
                     "4B single points. Below the threshold is low. For population density alone choose census CSV (match polygon codes) or a population grid with matching coverage polygons and no services.",
                     "اختر مضلعات 4B وحقل السكان ثم حقل عدد الخدمات أو نقاط 4B متطابقة. "
                     "التغطية منخفضة تحت الحد المحدد. للكثافة وحدها اختر جدول التعداد CSV بكود المنطقة أو شبكة سكان والمناطق المطابقة دون خدمات.")

    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterFile("AREAS", label("4B polygons", "مضلعات 4B")))
        self.addParameter(QgsProcessingParameterString("POPULATION", label("Population field", "حقل السكان"), optional=True))
        self.addParameter(QgsProcessingParameterFile("CENSUS", label("Census CSV (code,population,year,source or US NST-EST2019-ALLDATA)", "جدول التعداد CSV أو ملف الولايات الأمريكي 2010"), optional=True))
        self.addParameter(QgsProcessingParameterString("REGION_KEY", label("Polygon code field for census CSV", "حقل كود المنطقة لجدول التعداد"), defaultValue="code", optional=True))
        self.addParameter(QgsProcessingParameterEnum("POP_SOURCE", label("Population source", "مصدر السكان"),
                          options=["Local inputs / المدخلات المحلية", "Download GHSL 2025 / تحميل إسقاطات السكان",
                                   "Download GPW 2020 UN-adjusted / تحميل السكان المعدلة",
                                   "CAPMAS 2017 Egypt ADM1 / تعداد محافظات مصر"], defaultValue=0))
        self.addParameter(QgsProcessingParameterFile("TILES", label("Local count tile folder", "مجلد بلاطات السكان"),
                          behavior=QgsProcessingParameterFile.Folder, optional=True))
        self.addParameter(QgsProcessingParameterFile("COUNT_GRID", label("Local GHS-POP or GPW counts (native WGS84 GeoTIFF)", "أعداد السكان GHS-POP أو GPW المحلية بصيغة GeoTIFF"), optional=True))
        self.addParameter(QgsProcessingParameterFile("WORLDPOP", label("4B WorldPop data.tif instead of population field", "ملف WorldPop من 4B بدل حقل السكان"), optional=True))
        self.addParameter(QgsProcessingParameterString("COUNT", label("Service count field", "حقل عدد الخدمات"), optional=True))
        self.addParameter(QgsProcessingParameterFile("POINTS", label("4B service points", "نقاط الخدمات 4B"), optional=True))
        for key, en, ar in (
                ("ID", "Trusted service ID (one namespace)", "معرّف الخدمة الموثوق من مصدر واحد"),
                ("NAME", "Service name field", "حقل اسم الخدمة"),
                ("CATEGORY", "Service type field", "حقل نوع الخدمة")):
            self.addParameter(QgsProcessingParameterString("MATCH_" + key, label(en, ar), optional=True))
        self.addParameter(QgsProcessingParameterNumber("MATCH_RADIUS",
            label("Duplicate review radius (m)", "نطاق مراجعة التكرار بالمتر"),
            type=QgsProcessingParameterNumber.Double, defaultValue=25, minValue=0.01, maxValue=1000))
        self.addParameter(QgsProcessingParameterNumber("THRESHOLD", label("Minimum services per 10,000", "الحد الأدنى لكل ١٠ آلاف"),
                          type=QgsProcessingParameterNumber.Double, optional=True, minValue=0))
        self.addParameter(QgsProcessingParameterEnum("METRIC", label("Map indicator", "مؤشر الخريطة"),
                          options=["Services per 10,000 / خدمات لكل ١٠ آلاف", "Population per km² / كثافة السكان",
                                   "Services per km² / كثافة الخدمات", "Services per person / نصيب الفرد",
                                   "Low coverage / التغطية المنخفضة",
                                   "Population grid valid fraction / نسبة تغطية بيانات السكان",
                                   "Additional services to threshold / عجز الخدمات للوصول للحد"], defaultValue=0))
        self.addParameter(QgsProcessingParameterFolderDestination("OUTPUT", label("New folder", "مجلد جديد")))
        for key in ("GPKG", "PNG", "QML", "JSON"):
            self.addOutput(QgsProcessingOutputFile(key, key))

    @monitored
    def processAlgorithm(self, parameters, context, feedback):
        dest = Path(self.parameterAsString(parameters, "OUTPUT", context))
        points = self.parameterAsFile(parameters, "POINTS", context)
        raster = self.parameterAsFile(parameters, "WORLDPOP", context)
        try:
            index = self.parameterAsEnum(parameters, "METRIC", context)
            count = self.parameterAsString(parameters, "COUNT", context)
            census = self.parameterAsFile(parameters, "CENSUS", context)
            local = self.parameterAsFile(parameters, "COUNT_GRID", context)
            provider = self.parameterAsEnum(parameters, "POP_SOURCE", context)
            tiles = self.parameterAsFile(parameters, "TILES", context)
            if tiles and local:
                raise GeoError("Choose a tile folder or one file")
            local = local or tiles
            standalone = (raster or census or local or provider) and not points and not count and METRICS[index] in ("pop_km2", "wp_fraction")
            with TemporaryDirectory() as workspace:
                report = export(Path(self.parameterAsFile(parameters, "AREAS", context)),
                                self.parameterAsString(parameters, "POPULATION", context),
                                count,
                                Path(points) if points else None,
                                1 if standalone else self.parameterAsDouble(parameters, "THRESHOLD", context),
                                METRICS[index],
                                dest, context.transformContext(), lambda: check_cancelled(feedback),
                                Path(raster) if raster else None,
                                dict(id=self.parameterAsString(parameters, "MATCH_ID", context),
                                     name=self.parameterAsString(parameters, "MATCH_NAME", context),
                                     category=self.parameterAsString(parameters, "MATCH_CATEGORY", context),
                                     radius_m=self.parameterAsDouble(parameters, "MATCH_RADIUS", context)),
                                Path(census) if census else None,
                                self.parameterAsString(parameters, "REGION_KEY", context),
                                Path(local) if local else None, provider, workspace)
        except (ValueError, KeyError, TypeError, IndexError, OSError, RuntimeError, ArithmeticError) as exc:
            # Release Python exception frames holding QGIS objects before crossing SIP.
            message = str(exc)
        else:
            message = None
        if message is not None:
            raise QgsProcessingException(message)
        for warning in report["warnings"]:
            feedback.pushWarning(warning)
        feedback.setProgress(100)
        return dict(OUTPUT=str(dest), GPKG=str(dest / "data.gpkg"), PNG=str(dest / "preview.png"),
                    QML=str(dest / "style.qml"), JSON=str(dest / "map.json"))
