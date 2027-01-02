"""One mapped health sheet per polygon, distances on the WGS84 ellipsoid."""
import json
import math
from collections import Counter
from pathlib import Path

from qgis.PyQt.QtCore import QRectF
from qgis.PyQt.QtGui import QColor, QPen
from qgis.core import (QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsDistanceArea,
    QgsFeature, QgsGeometry, QgsPointXY, QgsProcessing, QgsProcessingAlgorithm, QgsProcessingException,
    QgsProcessingParameterFile, QgsProcessingOutputFile, QgsProcessingParameterBoolean, QgsProcessingParameterField,
    QgsProcessingParameterFolderDestination, QgsProcessingParameterNumber, QgsProcessingParameterRasterLayer,
    QgsProcessingParameterString, QgsProcessingParameterVectorLayer, QgsRectangle, QgsSpatialIndex, QgsVariantUtils)

from .health_validation import coverage, match_sites, egypt, medicare, provenance, satellite, scan
from .atlas import frame, extent_for
from .facility_sources import discover, deduplicate, TYPES
from .geo_store import Cache
from .health_data import ISO
from .global_check import verify, reconcile, OFFICES
from .pages import collection, pdf, paint, text, INK, PAPER
from .resilience import monitored
from .service_workflow import check_cancelled, label

STYLE = {
    "laboratory": ("#563584","معامل"), "ambulance_station": ("#995832","محطات إسعاف"),
    "hospital": ("#c63540","مستشفيات"), "clinic": ("#147899","عيادات"),
    "pharmacy": ("#147444","صيدليات"), "doctors": ("#73418d","أطباء"),
    "dentist": ("#bd5b16","أسنان"), "health_post": ("#40629e","نقاط صحية"),
    "ambulatory": ("#097976","رعاية خارجية"), "residential": ("#a34169","رعاية سكنية"),
    "treatment_center": ("#735c20","مراكز علاج")
}


def sheet(p, area, rows, stats, number, total, ar, context, check):
    def tr(en,arabic):
        return arabic if ar else en
    lon,lat = stats["origin"]
    ref = QgsCoordinateReferenceSystem()
    if not ref.createFromProj(f"+proj=aeqd +lat_0={lat} +lon_0={lon} +datum=WGS84 +units=m +no_defs"):
        raise ValueError("Cannot create local map projection")
    transform = QgsCoordinateTransform(QgsCoordinateReferenceSystem("EPSG:4326"),ref,context)
    polygon = QgsGeometry(area)
    polygon.transform(transform)
    box = QRectF(90,300,1800,1400)
    p.fillRect(0,0,2970,230,QColor(INK))
    text(p,90,20,2770,64,tr("HEALTH ACCESS   /   MAPPED SITES","الوصول للخدمات الصحية   /   مواقع مرصودة"),38,"#69d2bf",True,ar)
    text(p,90,95,2770,100,stats["area"],63,"white",True,ar)
    p.fillRect(box,QColor(PAPER))
    extent = extent_for(polygon.boundingBox(),8,0)
    draw,project = frame(p,extent,box)
    draw(polygon,"#dae8e8","#4d7183")
    p.save()
    p.setClipRect(box)
    for r in rows:
        check()
        point = project(transform.transform(QgsPointXY(r["lon"],r["lat"])))
        p.setPen(QPen(QColor("white"),2))
        p.setBrush(QColor(STYLE[r["category"]][0]))
        size = 8 if len(rows)>200 else 15
        p.drawEllipse(point,size,size)
    p.restore()
    p.setPen(QPen(QColor(INK),5))
    center = project(transform.transform(QgsPointXY(lon,lat)))
    p.drawLine(center.toPoint().x()-20,center.toPoint().y(),center.toPoint().x()+20,center.toPoint().y())
    p.drawLine(center.toPoint().x(),center.toPoint().y()-20,center.toPoint().x(),center.toPoint().y()+20)
    step = 10**math.floor(math.log10(extent.width()/3))
    p.fillRect(90,1745,int(1800*step/extent.width()),10,QColor(INK))
    text(p,90,1760,900,74,f"{step:g} m   /   AEQD",32)
    text(p,1950,275,910,110,tr("Mapped sites","المواقع المرصودة")+f"   {len(rows)}",50,INK,True,ar)
    counts = Counter(r["category"] for r in rows)
    for i,kind in enumerate(sorted(counts)):
        color,arabic = STYLE[kind]
        y = 405+i*73
        p.fillRect(1960,y+14,35,35,QColor(color))
        text(p,2010,y,850,70,tr(kind.replace("_"," "),arabic)+f"   {counts[kind]}",36,INK,False,ar)
    for i,line in enumerate((
        tr("+  Interior sample","نقطة قياس داخلية  +"),
        tr("Nearest in extract","الأقرب في البيانات")+f"   {stats['meters']/1000:.2f} km",
        tr("Straight-line estimate","تقدير بخط مستقيم")+f"   {stats['minutes']:.1f} min",
        f"{stats['speed_kmh']:g} km/h   ·   {stats['radius_m']:g} m   ·   "+tr("radius","نطاق"),
        tr("Coverage may be incomplete","قد تكون التغطية غير مكتملة"))):
        text(p,1940,1230+i*106,930,90,line,35,INK,i==1,ar)
    text(p,90,1840,2700,72,", ".join(sorted({r["provider"] for r in rows})) or
         tr("No mapped sites inside","لا توجد مواقع مرصودة بالداخل"),32)
    text(p,90,1940,2460,84,stats["credit"],29)
    text(p,2590,1940,290,84,f"{number} / {total}",36,INK,True)


def nearest(origin, index, points, measure, check):
    first = index.nearestNeighbor(origin,1)[0]
    initial = measure.measureLine(origin,points[first])
    # Spherical cap with a conservative radius below WGS84's minimum curvature.
    delta = initial/6300000 + 1e-9
    lat = math.radians(origin.y())
    if abs(lat)+delta >= math.pi/2:
        candidates = points
    else:
        dx = math.degrees(math.asin(math.sin(delta)/math.cos(lat)))
        dy = math.degrees(delta)
        if abs(origin.x())+dx>=180:
            candidates = points
        else:
            candidates = index.intersects(QgsRectangle(origin.x()-dx,origin.y()-dy,origin.x()+dx,origin.y()+dy))
    def rank(i):
        check()
        return measure.measureLine(origin,points[i]),i
    return min(map(rank,candidates))


def ring(measure, point, radius):
    circle = [measure.computeSpheroidProject(point,radius,i*math.pi/24) for i in range(48)]
    if any(abs(p.x()-point.x())>180 for p in circle):
        raise ValueError("Radius crosses date line. Use a smaller radius.")
    return QgsGeometry.fromPolygonXY([circle+[circle[0]]])


def feature(geom, properties):
    return dict(type="Feature",geometry=json.loads(geom.asJson(10)),properties=properties)


def export(areas, field, records, audit, dest, radius, speed, raster, ar, context, check, progress, built=None, roster=None, cover_cache=None, tile_limit=3):
    ref = QgsCoordinateReferenceSystem("EPSG:4326")
    transform = QgsCoordinateTransform(areas.crs(),ref,context)
    transform.setAllowFallbackTransforms(False)
    measure = QgsDistanceArea()
    measure.setSourceCrs(ref,context)
    measure.setEllipsoid("WGS84")
    if raster:
        if not raster.isValid() or not raster.crs().isValid() or raster.bandCount()!=1:
            raise ValueError("Expected a single band travel time raster in seconds")
        raster_transform = QgsCoordinateTransform(ref,raster.crs(),context)
    if built:
        if not built.isValid() or not built.crs().isValid() or built.bandCount()!=1:
            raise ValueError("Expected one built-up fraction band")
        to_built = QgsCoordinateTransform(ref,built.crs(),context)
        to_built.setAllowFallbackTransforms(False)
        audit["built_up"] = dict(layer=built.name(), meaning="0–1 built-up fraction, not facility type")
    index, points = QgsSpatialIndex(), {}
    for i,row in enumerate(records):
        check()
        points[i] = QgsPointXY(row["lon"],row["lat"])
        f = QgsFeature()
        f.setId(i)
        f.setGeometry(QgsGeometry.fromPointXY(points[i]))
        if not index.addFeature(f):
            raise ValueError("Cannot index health facilities")
    if not points:
        raise ValueError("No verified locations available for the selected categories")
    osm = any(s["provider"].startswith("OSM") for s in records)
    credit = "© OpenStreetMap contributors · ODbL · openstreetmap.org/copyright" if osm else "Government register · See access.json"
    total = areas.featureCount()
    if total<=0:
        raise ValueError("No polygons")
    interior, hospitals = set(), {}
    ids, names, summaries = set(), set(), []
    with collection(dest,check) as stage:
        with pdf(stage/"health.pdf",144,True) as (writer,painter):
            for n,area in enumerate(areas.getFeatures(),1):
                check()
                name = str(area[field]).strip()
                geom = area.geometry()
                if not name or QgsVariantUtils.isNull(area[field]) or name in names or geom.isEmpty():
                    raise ValueError("Use unique nonempty area labels and valid polygons")
                names.add(name)
                geom.transform(transform)
                if geom.boundingBox().width()>180 or not geom.isGeosValid():
                    raise ValueError("Invalid or antimeridian polygon")
                prepared = QgsGeometry.createGeometryEngine(geom.constGet())
                prepared.prepareGeometry()
                inside = []
                for i in sorted(index.intersects(geom.boundingBox())):
                    check()
                    point_geometry = QgsGeometry.fromPointXY(points[i])
                    if prepared.contains(point_geometry.constGet()):
                        inside.append(records[i])
                        interior.add(i)
                        ids.add(i)
                if roster:
                    hospitals[name] = {r["uid"] for r in inside if r["category"] == "hospital"}
                origin = geom.pointOnSurface().asPoint()
                meters,j = nearest(origin,index,points,measure,check)
                ids.add(j)
                model = None
                if raster:
                    value,ok = raster.dataProvider().sample(raster_transform.transform(origin),1)
                    if ok and math.isfinite(value) and value>=0:
                        model = value/60
                stats = dict(area=name, origin=[origin.x(),origin.y()], count=len(inside),
                             categories=dict(Counter(r["category"] for r in inside)), nearest=records[j]["uid"],
                             meters=meters, minutes=meters*.06/speed, speed_kmh=speed, model_minutes=model,
                             radius_m=radius, within_radius=meters<=radius, credit=credit)
                if built:
                    samples = []
                    for row in inside:
                        check()
                        pt = QgsPointXY(row["lon"], row["lat"])
                        v, ok = built.dataProvider().sample(to_built.transform(pt), 1)
                        if ok and math.isfinite(v) and 0 <= v <= 1:
                            samples.append(v)
                    stats["built_up"] = dict(valid=len(samples), missing=len(inside)-len(samples),
                        coverage_pct=100*len(samples)/len(inside) if inside else None,
                        mean_fraction=sum(samples)/len(samples) if samples else None)
                summaries.append(stats)
                if n>1 and not writer.newPage():
                    raise OSError("Cannot create atlas page")
                paint(painter,lambda p:sheet(p,geom,inside,stats,n,total,ar,context,check),2970,2100)
                progress(85*n/total)
        if len(names)!=total:
            raise ValueError("Incomplete atlas")
        for filename,buffers in (("sites.geojson",False),("radii.geojson",True)):
            with (stage/filename).open("w",encoding="utf-8") as stream:
                stream.write('{"type":"FeatureCollection","features":[')
                for k,i in enumerate(sorted(ids)):
                    check()
                    if k:
                        stream.write(",")
                    geometry = ring(measure,points[i],radius) if buffers else QgsGeometry.fromPointXY(points[i])
                    json.dump(feature(geometry,records[i]),stream,ensure_ascii=False,allow_nan=False)
                stream.write("]}")
        if roster:
            audit["hospital_coverage"] = coverage(Path(roster), audit["country"], hospitals, check)
        if cover_cache:
            audit["worldcover"] = satellite(cover_cache, [points[i] for i in sorted(interior)], check, tile_limit)
        # Keep nearby outside references out of area counts.
        import csv
        with (stage/"mapped_regions.csv").open("w",encoding="utf-8-sig",newline="") as stream:
            writer = csv.writer(stream)
            columns = sorted(audit.get("categories",TYPES))
            writer.writerow(["area","mapped_objects",*columns])
            for item in summaries:
                title = item["area"]
                if title.lstrip().startswith(("=","+","-","@")):
                    title = "'"+title
                writer.writerow([title,item["count"],*(item["categories"].get(k,0) for k in columns)])
        audit.update(areas=summaries, scope="Interior points plus nearest references. Not a census of all sites.",
                     coverage="strict containment; overlapping polygons counted separately",sites=len(ids),
                     timing="straight line at user speed, not routing. Optional raster sampled independently.",
                     travel_raster=raster.name() if raster else None, attribution=credit)
        (stage/"access.json").write_text(json.dumps(audit,ensure_ascii=False,indent=2,allow_nan=False),encoding="utf-8")


class FacilityAtlas(QgsProcessingAlgorithm):
    def name(self):
        return "health_access_atlas"

    def displayName(self):
        return label("Health access atlas", "أطلس الوصول للخدمات الصحية")

    def group(self):
        return label("Global atlas data", "بيانات الأطلس العالمي")

    def groupId(self):
        return "globalatlas"

    def createInstance(self):
        return FacilityAtlas()

    def shortHelpString(self):
        return label("One PDF page per polygon. Use matching country boundaries. OSM is supplementary. "
                     "Times use straight-line distance from an interior point, not road directions. "
                     "Optional independent travel raster in seconds.",
                     "صفحة لكل منطقة. اختر حدود الدولة المطابقة. بيانات الشارع المفتوح مساعدة. "
                     "الزمن تقديري من نقطة داخلية بخط مستقيم. يمكن إضافة طبقة زمن بالثواني.")

    def initAlgorithm(self, config=None):
        add = self.addParameter
        add(QgsProcessingParameterString("ISO",label("Country ISO3","رمز الدولة"),defaultValue="EGY"))
        add(QgsProcessingParameterVectorLayer("AREAS",label("Administrative polygons","حدود المناطق"),
                                               [QgsProcessing.TypeVectorPolygon]))
        add(QgsProcessingParameterField("NAME",label("Unique label","اسم أو كود فريد"),parentLayerParameterName="AREAS"))
        add(QgsProcessingParameterString("KINDS",label("Categories, comma-separated (empty for all)",
            "الفئات مفصولة بفاصلة إنجليزية، فارغ للكل"),optional=True))
        for key,en,ar,default,lo,hi in (("RADIUS","Radius in metres","النطاق بالمتر",1000,1,100000),
                                        ("SPEED","Scenario km/h","السرعة المفترضة كم/س",5,0.1,300)):
            add(QgsProcessingParameterNumber(key,label(en,ar),type=QgsProcessingParameterNumber.Double,
                                             defaultValue=default,minValue=lo,maxValue=hi))
        add(QgsProcessingParameterRasterLayer("SECONDS",label("Travel surface in seconds","طبقة زمن الوصول بالثواني"),optional=True))
        for key,en,ar,default in (("OSM","Include OpenStreetMap","تضمين خريطة الشارع المفتوح",True),
                                  ("ARABIC","Arabic PDF","أطلس عربي",True),("OFFLINE","Cache only","دون إنترنت",False)):
            add(QgsProcessingParameterBoolean(key,label(en,ar),default))
        add(QgsProcessingParameterFile("SCAN",label("Local PDF for OCR review","ملف ممسوح للمراجعة"),optional=True))
        add(QgsProcessingParameterFile("ROSTER",label("Hospital ID crosswalk CSV","جدول مطابقة المستشفيات"),optional=True))
        add(QgsProcessingParameterNumber("TILE_LIMIT",label("Maximum tiles (180 MiB each)","أقصى عدد بلاطات حتى 180 ميجابايت للبلاطة"),
            type=QgsProcessingParameterNumber.Integer,defaultValue=3,minValue=1,maxValue=100))
        add(QgsProcessingParameterBoolean("COVER_CHECK",label("ESA WorldCover","فحص العمران"),False))
        add(QgsProcessingParameterBoolean("GLOBAL_CHECK",label("Fetch national indicators","جلب مؤشرات الدولة"),False))
        add(QgsProcessingParameterFile("REFERENCE",label("National totals CSV/XLSX/PDF","الإجماليات القومية"),optional=True))
        add(QgsProcessingParameterRasterLayer("BUILT",label("Built-up fraction 0–1","نسبة العمران من صفر إلى واحد"),optional=True))
        add(QgsProcessingParameterFolderDestination("OUTPUT",label("New folder","مجلد جديد")))
        for key in ("PDF","POINTS","RADII","JSON"):
            self.addOutput(QgsProcessingOutputFile(key,key))

    @monitored
    def processAlgorithm(self,parameters,context,feedback):
        def check():
            check_cancelled(feedback)

        def flag(k):
            return self.parameterAsBool(parameters,k,context)
        iso = self.parameterAsString(parameters,"ISO",context).strip().upper()
        areas = self.parameterAsVectorLayer(parameters,"AREAS",context)
        field = self.parameterAsString(parameters,"NAME",context)
        kinds = {v.strip() for v in self.parameterAsString(parameters,"KINDS",context).split(",") if v.strip()} or TYPES
        dest = Path(self.parameterAsString(parameters,"OUTPUT",context))
        if (iso not in ISO or kinds-TYPES or not areas or not areas.crs().isValid()
                or areas.fields().indexOf(field)<0 or dest.exists()):
            raise QgsProcessingException("Check country, categories, areas, label and new folder")
        try:
            cache = Cache(offline=flag("OFFLINE"),download_mb=40,retries=1)
            rows,audit = discover(cache,iso,flag("OSM"),check)
            if audit["failures"]:
                feedback.pushWarning(label("Some sources unavailable. See access.json","بعض المصادر غير متاحة، راجع التقرير"))
            if audit.get("osm_route"):
                feedback.pushWarning(label("OSM locations are supplementary","مواقع خريطة الشارع المفتوح مساعدة"))
            selected = [r for r in rows if r["category"] in kinds]
            audit["site_matches"] = match_sites(selected,check)
            rows,merged = deduplicate(selected,check)
            audit.update(duplicates=merged, categories=sorted(kinds), retained_country_extract=len(rows))
            audit["statistical_office_reference"] = OFFICES.get(iso)
            audit["national"] = verify(cache,iso,check) if flag("GLOBAL_CHECK") else {}
            if iso == "USA" and flag("GLOBAL_CHECK"):
                medicare(cache,audit,check)
            if iso == "EGY" and flag("GLOBAL_CHECK"):
                egypt(cache,audit,check)
                if audit["national"]["capmas_hospitals"].get("origin")=="bundled_snapshot":
                    feedback.pushWarning(label("Archived CAPMAS 2024 totals","تم استخدام نسخة أرشيفية من بيانات الجهاز لعام 2024"))
            if audit["national"].get("failures"):
                feedback.pushWarning(label("Partial national coverage","تغطية المؤشرات القومية جزئية"))
            reference = self.parameterAsFile(parameters,"REFERENCE",context)
            if reference:
                audit["reference"] = reconcile(Path(reference),iso,audit["national"],check)
            scanned = self.parameterAsFile(parameters,"SCAN",context)
            if scanned:
                audit["ocr"] = scan(Path(scanned),check)
            audit["provenance"] = provenance(audit)
            roster = self.parameterAsFile(parameters,"ROSTER",context)
            if roster and "hospital" not in kinds:
                raise ValueError("Include hospitals to assess coverage")
            export(areas,field,rows,audit,dest,self.parameterAsDouble(parameters,"RADIUS",context),
                   self.parameterAsDouble(parameters,"SPEED",context),
                   self.parameterAsRasterLayer(parameters,"SECONDS",context),flag("ARABIC"),
                   context.transformContext(),check,feedback.setProgress,self.parameterAsRasterLayer(parameters,"BUILT",context),
                   roster, Cache(offline=flag("OFFLINE"),download_mb=180,retries=1) if flag("COVER_CHECK") else None,
                   self.parameterAsInt(parameters,"TILE_LIMIT",context))
        except (ImportError, ValueError, OSError, KeyError, TypeError, RuntimeError) as exc:
            raise QgsProcessingException(str(exc)) from exc
        return dict(OUTPUT=str(dest),PDF=str(dest/"health.pdf"),POINTS=str(dest/"sites.geojson"),
                    RADII=str(dest/"radii.geojson"),JSON=str(dest/"access.json"))
