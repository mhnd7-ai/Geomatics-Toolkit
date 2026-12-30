"""Health tables and census-linked service indicators for QGIS Processing."""
import csv
import json
from pathlib import Path

from qgis.core import (QgsProcessingAlgorithm, QgsProcessingException, QgsProcessingOutputFile,
                       QgsProcessingParameterBoolean, QgsProcessingParameterEnum, QgsProcessingParameterFile,
                       QgsProcessingParameterFolderDestination, QgsProcessingParameterNumber,
                       QgsProcessingParameterString, QgsVariantUtils)

from .geo_store import Cache
from .health_data import ISO, discover_sites, global_health, malaysia, mapped
from .indicator_algorithm import census_layer, write_indicators
from .indicators import read
from .pages import collection
from .resilience import monitored
from .service_workflow import label, check_cancelled


class HealthTables(QgsProcessingAlgorithm):
    def name(self):
        return "health_tables"

    def displayName(self):
        return label("Discover health indicators", "اكتشاف المؤشرات الصحية")

    def groupId(self):
        return "globalatlas"

    def group(self):
        return label("Global atlas data", "بيانات الأطلس العالمي")

    def createInstance(self):
        return type(self)()

    def shortHelpString(self):
        return label("Country series use WHO with World Bank rate fallback. Year 0 selects each series separately. "
                     "Malaysia mode uses public beds and same-year population in states and federal territories.",
                     "سنة صفر تختار أحدث سنة لكل مؤشر على حدة. وضع ماليزيا خاص بأسرّة القطاع العام.")

    def common(self, outputs):
        self.addParameter(QgsProcessingParameterBoolean("OFFLINE",label("Cache only","دون إنترنت"),False))
        self.addParameter(QgsProcessingParameterFolderDestination("OUTPUT",label("New folder","مجلد جديد")))
        for key in outputs:
            self.addOutput(QgsProcessingOutputFile(key,key))

    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterEnum("MODE", label("Scope","النطاق"),
            options=[label("Countries","دول"),label("Malaysia states","ولايات ماليزيا")],defaultValue=0))
        self.addParameter(QgsProcessingParameterString("ISO",label("Country codes","رموز الدول"),defaultValue="EGY"))
        self.addParameter(QgsProcessingParameterNumber("YEAR",label("Year (0 for latest)","السنة (صفر للأحدث)"),
                          defaultValue=0,minValue=0,maxValue=9999))
        self.addParameter(QgsProcessingParameterNumber("TARGET",label("Malaysia beds target per 10000",
            "هدف أسرّة ماليزيا لكل ١٠ آلاف"),type=QgsProcessingParameterNumber.Double,optional=True,minValue=0))
        self.common(("CSV","JSON"))

    @monitored
    def processAlgorithm(self, parameters, context, feedback):
        def check():
            check_cancelled(feedback)

        dest = Path(self.parameterAsString(parameters,"OUTPUT",context))
        try:
            cache = Cache(offline=self.parameterAsBool(parameters,"OFFLINE",context),download_mb=24)
            year = self.parameterAsInt(parameters,"YEAR",context)
            if year != self.parameterAsDouble(parameters,"YEAR",context):
                raise ValueError("Use a whole year")
            if self.parameterAsEnum(parameters,"MODE",context):
                target = None if parameters.get("TARGET") in (None,"") else self.parameterAsDouble(parameters,"TARGET",context)
                report = malaysia(cache,year,target,check)
            else:
                countries = {s.strip().upper() for s in self.parameterAsString(parameters,"ISO",context).split(",")}
                if countries-ISO:
                    raise ValueError("Use comma-separated ISO alpha-3 country codes")
                report = global_health(cache,countries,year,check)
            if not report["rows"]:
                raise ValueError("No observations for requested scope and year")
            report["requested_year"] = year
            if report["failures"] or report["missing"] or any(r["evidence"]["alternative"] for r in report["rows"]):
                feedback.pushWarning(label("Partial coverage or fallback. Check health.json",
                                           "تغطية جزئية أو مصدر بديل. راجع التقرير"))
            with collection(dest,check) as stage:
                with (stage/"health.csv").open("w",encoding="utf-8",newline="") as stream:
                    writer = csv.DictWriter(stream,fieldnames=["area","year","indicator","value","unit","source",
                        "series","population","rate","balance","alternative","cache"],extrasaction="ignore")
                    writer.writeheader()
                    for row in report["rows"]:
                        check()
                        writer.writerow(dict(row,**row["evidence"]))
                (stage/"health.json").write_text(json.dumps(report,indent=2,allow_nan=False),encoding="utf-8")
        except (OSError,ValueError,TypeError,KeyError) as exc:
            raise QgsProcessingException(str(exc)) from exc
        return dict(OUTPUT=str(dest),CSV=str(dest/"health.csv"),JSON=str(dest/"health.json"))


class HealthMap(HealthTables):
    def name(self):
        return "health_services"

    def displayName(self):
        return label("Map health service coverage", "توزيع الخدمات الصحية والعجز والفائض")

    def shortHelpString(self):
        return label("Use F7 census polygons. US CBP employer establishments exclude Puerto Rico. "
                     "Allow partial coverage to keep missing codes NULL. Local health catalogues may specify planning targets.",
                     "استخدم حزمة تعداد بحدودها. فعّل التغطية الجزئية لترك المناطق غير المتاحة فارغة. "
                     "أدخل الأهداف التخطيطية في الفهرس المحلي.")

    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterFile("SOURCE",label("Census source.json","مصدر التعداد"),extension="json"))
        self.addParameter(QgsProcessingParameterFile("CATALOG",label("Health catalogue","فهرس الصحة"),
                                                     extension="json",optional=True))
        self.addParameter(QgsProcessingParameterBoolean("AUTO",label("Discover US CBP","اكتشاف بيانات أمريكا"),True))
        self.addParameter(QgsProcessingParameterBoolean("PARTIAL",label("Allow partial coverage","السماح بتغطية جزئية"),False))
        self.common(("GPKG","JSON"))

    def checkParameterValues(self,parameters,context):
        ok, reason = super().checkParameterValues(parameters,context)
        if not ok:
            return ok, reason
        try:
            report, _, layer, key, codes = census_layer(
                Path(self.parameterAsFile(parameters,"SOURCE",context)), lambda:None, False)
            scope = report["scope"]
            auto = self.parameterAsBool(parameters,"AUTO",context) and scope[0]=="USA"
            partial = self.parameterAsBool(parameters,"PARTIAL",context)
            catalog = self.parameterAsFile(parameters,"CATALOG",context)
            if not auto:
                if not catalog:
                    return False, label("Supply a health catalogue","أضف فهرس بيانات الصحة")
                mapped(read(Path(catalog))[0],scope,dict.fromkeys(codes),{},partial,lambda:None)
            elif not partial and not catalog and "72" in codes:
                return False, label("CBP excludes Puerto Rico. Enable partial coverage.",
                                    "لا تشمل البيانات بورتوريكو، فعّل التغطية الجزئية.")
        except (OSError,ValueError,TypeError,KeyError,RecursionError) as exc:
            return False, str(exc)
        return True, ""

    @monitored
    def processAlgorithm(self, parameters, context, feedback):
        def check():
            check_cancelled(feedback)

        dest = Path(self.parameterAsString(parameters,"OUTPUT",context))
        try:
            source = Path(self.parameterAsFile(parameters,"SOURCE",context))
            report, source_hash, base, key, codes = census_layer(source,check,True)
            populations = {}
            for f in base.getFeatures():
                check()
                pop = f["f6_people"]
                populations[str(f[key])] = None if QgsVariantUtils.isNull(pop) else pop
            scope = report["scope"]
            catalog = self.parameterAsFile(parameters,"CATALOG",context)
            data, digest = read(Path(catalog)) if catalog else ({},None)
            failures, discovered = [], {}
            if self.parameterAsBool(parameters,"AUTO",context):
                cache = Cache(offline=self.parameterAsBool(parameters,"OFFLINE",context),download_mb=24)
                discovered = discover_sites(cache,scope,failures,check)
            if not discovered and not data.get("indicators"):
                raise ValueError("No matching provider. Supply a reviewed local health catalogue.")
            columns, details = mapped(data,scope,populations,discovered,
                                       self.parameterAsBool(parameters,"PARTIAL",context),check)
            for name, info in details.items():
                if info.get("missing") or info.get("classification") or info.get("selected"):
                    feedback.pushWarning(f"{name}: {len(columns[name])}/{len(codes)} {info.get('declared_kind','')}")
            if failures:
                feedback.pushWarning(label("Provider unavailable. Check local provenance","تعذر الاتصال، راجع المصدر المحلي"))
            audit = dict(census=report,source_sha256=source_hash,catalogue_sha256=digest,indicators=details,
                         failures=failures,balance="count minus ceiling of user target per 10000 times population / 10000")
            write_indicators(base,key,codes,columns,audit,dest,context,check)
        except (OSError,ValueError,TypeError,KeyError,RecursionError) as exc:
            raise QgsProcessingException(str(exc)) from exc
        return dict(OUTPUT=str(dest),GPKG=str(dest/"data.gpkg"),JSON=str(dest/"indicators.json"))


class WorldCoverage(HealthTables):
    def name(self):
        return "country_coverage"

    def displayName(self):
        return label("Audit indicators for 195 countries", "تغطية المؤشرات في 195 دولة")

    def shortHelpString(self):
        return label("Compare years and sources in matrix.csv. See gaps.csv for leads. Mapped features are not official totals. Missing is not zero.",
                     "راجع السنوات والمصادر في matrix.csv والفجوات في gaps.csv. عناصر الخريطة ليست إحصاءات رسمية. المفقود ليس صفراً.")

    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterBoolean("REPORTS",label("Read HOT reports for 195 countries per sector","قراءة تقارير الخرائط حتى 195 دولة"),False))
        self.addParameter(QgsProcessingParameterBoolean("DISCOVERY",label(
            "Add schools, health, culture, transport and civic directories (extra downloads)",
            "حصر خدمات الصحة والتعليم والثقافة والآثار والنقل والخدمات العامة (تنزيلات إضافية)"),False))
        self.common(("CSV","JSON"))
        self.addOutput(QgsProcessingOutputFile("CARDS",label("Offline place search","البحث الجغرافي وبطاقات الأماكن")))

    @monitored
    def processAlgorithm(self, parameters, context, feedback):
        from .coverage_world import collect, write_report
        def check():
            check_cancelled(feedback)
        dest = Path(self.parameterAsString(parameters,"OUTPUT",context))
        if dest.exists():
            raise QgsProcessingException("Use a new output folder")
        cache = Cache(offline=self.parameterAsBool(parameters,"OFFLINE",context),download_mb=50,retries=1)
        reports = self.parameterAsBool(parameters,"REPORTS",context)
        report = collect(cache,check,reports)
        if self.parameterAsBool(parameters,"DISCOVERY",context):
            from .facility_discovery import discover
            from .facility_counts import integrate
            discover(cache,report,check,reports)
            integrate(cache,report,check)
            from .service_inventory import collect_services
            collect_services(cache,report,check)
        if report["failures"]:
            feedback.pushWarning(label("Some providers unavailable","بعض المصادر غير متاحة"))
        with collection(dest,check) as stage:
            write_report(stage,report)
            from .place_cards import write_cards
            from .coverage_matrix import observations
            check()
            write_cards(stage/"places.html", observations(report), report["as_of"])
            check()
        return dict(OUTPUT=str(dest),CSV=str(dest/"countries.csv"),JSON=str(dest/"coverage.json"),CARDS=str(dest/"places.html"))
