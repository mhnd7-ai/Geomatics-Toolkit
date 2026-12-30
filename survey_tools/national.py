"""Fixed census editions, verified before parsing or joining."""
import csv
import io
import json
import zipfile
from tempfile import TemporaryDirectory
from pathlib import Path

from .resilience import monitored
from qgis.core import (QgsProcessingAlgorithm, QgsProcessingException, QgsProcessingOutputFile,
                       QgsProcessingParameterBoolean, QgsProcessingParameterEnum, QgsProcessingParameterFile,
                       QgsProcessingParameterFolderDestination)

from .census_table import US_URL, US_TABLE, CAPMAS, CAPMAS_URL
from .geo_store import MB, filehash
from .pages import collection
from .service_workflow import check_cancelled, label
from .source_algorithm import ITER, INEGI
from .census_global import EXTRA, COUNTRIES, extract
from .census_recovery import verified
from .geo_store import GeoError
from .census_refresh import IRELAND, irish, us2020, discover

BR = "https://apisidra.ibge.gov.br/values/t/4714/n3/all/v/93/p/2022"
EDITIONS = {
    ("USA",1,2010): ("US Census Bureau", US_URL, US_TABLE, "states.csv"),
    ("BRA",1,2022): ("IBGE SIDRA", BR,
                     "3bffd8eef8d0ca97edf33d3d46b55a672a019ec9a3b287ec73ad6da61d037a0a", "ibge.json"),
    ("MEX",2,2020): ("INEGI Ciudad de México", ITER,
                     "45b70f15f12564eeb5593ebb1b4ad0968d75896cef2d5888098bc0ff4259af27", "iter.zip"),
    ("GBR",2,2021): ("ONS England and Wales LTLA", "https://www.nomisweb.co.uk/output/census/2021/census2021-ts001.zip",
                     "b724c1208b7628c7c558156fcc619446486353a12d0b6e0bf388add225653dc6","ts001.zip"),
    ("EGY",1,2017): ("CAPMAS (verified transcription / نقل مُراجع)", CAPMAS_URL,
                     "8f49ca0d8d2dd39d4e3e6a41c772968d8ed2a19607af7dd5d5a47634f8ef6ab5","capmas.csv"),
    ("USA",1,2020): ("US Census Bureau", "https://www2.census.gov/programs-surveys/decennial/2020/data/apportionment/apportionment-2020-table02.xlsx",
                     "70346bd7bb2019b48e7da57dcfc9ebdcbfcafdbec7650a5dd1d9638b1968a9e9","resident.xlsx"),
    ("IRL",1,2022): ("CSO Ireland",IRELAND,
                     "4c6db8dc2ab548344fe6d3cdca39fda3ba8ac53944edaf036eff87b8723a539b","cso.json")
}


EDITIONS.update(EXTRA)


def counts(path, scope, check):
    if scope not in EDITIONS or filehash(path,check) != EDITIONS[scope][2]:
        raise ValueError("Unrecognized national census edition or checksum")
    if scope in EXTRA:
        return extract(path,scope)
    if scope==("USA",1,2020):
        return us2020(path)
    if scope[0]=="IRL":
        return irish(json.loads(path.read_bytes()),scope[2])[1]
    values = {}

    def add(code, value):
        if code in values or not value.isdecimal() or not code.isdecimal():
            raise ValueError("Invalid census record")
        values[code] = int(value)

    if scope[0] == "USA":
        with path.open(encoding="ascii",newline="") as stream:
            for row in csv.DictReader(stream):
                check()
                if row["SUMLEV"] == "040":
                    add(row["STATE"],row["CENSUS2010POP"])
        valid = len(values)==52 and sum(values.values())-values["72"]==308745538
    elif scope[0] == "BRA":
        for row in json.loads(path.read_bytes())[1:]:
            check()
            if (row["NC"],row["D2C"],row["D3C"],row["MC"]) != ("3","93","2022","45"):
                raise ValueError("Unexpected SIDRA series")
            add(row["D1C"],row["V"])
        valid = len(values)==27 and sum(values.values())==203080756
    elif scope[0]=="GBR":
        with zipfile.ZipFile(path) as archive, archive.open("census2021-ts001-ltla.csv") as data:
            rows = csv.reader(io.TextIOWrapper(data,encoding="utf-8-sig",newline=""))
            next(rows)
            for year,_,code,total,household,communal in rows:
                check()
                if (year!="2021" or code in values or code[0] not in "EW"
                        or int(household)+int(communal)!=int(total)):
                    raise ValueError("Unexpected ONS data")
                values[code] = int(total)
        valid = len(values)==331 and sum(values.values())==59597541
    elif scope[0]=="EGY":
        with path.open(encoding="ascii") as stream:
            values = {code:int(value) for code,value in csv.reader(stream)}
        valid = len(values)==27 and sum(values.values())==94798827
    else:
        member = "iter_09_cpv2020/conjunto_de_datos/conjunto_de_datos_iter_09CSV20.csv"
        with zipfile.ZipFile(path) as archive, archive.open(member) as data:
            for row in csv.DictReader(io.TextIOWrapper(data,encoding="utf-8-sig",newline="")):
                check()
                if row["LOC"]=="0000" and row["MUN"]!="000":
                    add(row["ENTIDAD"]+row["MUN"],row["POBTOT"])
        valid = values == INEGI
    if not valid:
        raise ValueError("National control totals failed")
    return values


def egypt_publication(stage,check):
    """Fetch the cited publication separately. It never supplies unchecked counts."""
    url = CAPMAS_URL.split("#")[0]
    check()
    with TemporaryDirectory(dir=stage) as folder:
        paper = Path(folder)/"egypt-in-numbers2018.pdf"
        try:
            retrieval = verified(url,paper,"aecf49bb0dfc603fabe347bfbad160c093380978fa985bf432ed57f958e0c90f",check,16*MB)
            digest = filehash(paper,check)
            if digest!="aecf49bb0dfc603fabe347bfbad160c093380978fa985bf432ed57f958e0c90f":
                raise ValueError("Publication digest differs")
        except InterruptedError:
            raise
        except (ValueError,OSError) as exc:
            return dict(url=url,status="unavailable",errors=[str(exc)])
        paper.rename(stage/paper.name)
        return dict(url=url,sha256=digest,file=paper.name,retrieval=retrieval,
                    status="cached" if retrieval["mode"]=="verified-cache" else "downloaded")


class National(QgsProcessingAlgorithm):
    def name(self):
        return "national_census"

    def displayName(self):
        return label("Retrieve official census counts", "جلب التعداد الرسمي")

    def group(self):
        return label("Global atlas data", "بيانات الأطلس العالمي")

    def groupId(self):
        return "globalatlas"

    def createInstance(self):
        return National()

    def shortHelpString(self):
        return label("Download one published edition or verify its original local file. "
                     "Use RAW in an F6 catalogue. US includes Puerto Rico separately.",
                     "نزّل إصدار التعداد أو تحقق من ملفه الأصلي المحلي. استخدم الملف الأصلي في فهرس F6.")

    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterEnum("EDITION",label("Edition","الإصدار"),
            options=[f"{spec[0]} {year} ADM{level}" for (_,level,year),spec in EDITIONS.items()]))
        self.addParameter(QgsProcessingParameterFile("LOCAL",label("Original file (offline)","ملف أصلي محلي"),optional=True))
        self.addParameter(QgsProcessingParameterBoolean("LATEST",label(
            "Check census catalogue and refresh supported editions",
            "فحص فهرس التعداد وتحديث الإصدارات المدعومة"),defaultValue=False))
        self.addParameter(QgsProcessingParameterBoolean("MIRROR",label(
            "Allow third-party mirror of Egypt 2017 polygons",
            "السماح بنسخة حدود مصر 2017 المستضافة عند طرف ثالث"),defaultValue=False))
        self.addParameter(QgsProcessingParameterBoolean("BOUNDARIES",label(
            "Include same-year boundaries",
            "تنزيل حدود سنة التعداد"),defaultValue=False))
        self.addParameter(QgsProcessingParameterFile("LOCAL_ZIP",label(
            "Original boundaries ZIP or GeoJSON for offline use","أرشيف الحدود الأصلي دون إنترنت"),optional=True))
        self.addParameter(QgsProcessingParameterFolderDestination("OUTPUT",label("New folder","مجلد جديد")))
        for key in ("RAW","CSV","JSON","GPKG"):
            self.addOutput(QgsProcessingOutputFile(key,key))

    @monitored
    def processAlgorithm(self, parameters, context, feedback):
        scope = list(EDITIONS)[self.parameterAsEnum(parameters,"EDITION",context)]
        publisher,url,digest,name = EDITIONS[scope]
        local = self.parameterAsFile(parameters,"LOCAL",context)
        from .census_boundaries import attach, BOUNDARIES
        archive = self.parameterAsFile(parameters,"LOCAL_ZIP",context)
        include = self.parameterAsBool(parameters,"BOUNDARIES",context) or bool(archive)
        latest = self.parameterAsBool(parameters,"LATEST",context)
        if latest and (local or archive):
            raise QgsProcessingException("Live refresh cannot use local files")
        if include and scope[0]=="EGY" and not self.parameterAsBool(parameters,"MIRROR",context):
            raise QgsProcessingException("Egypt 2017 requires explicit acceptance of the third-party mirror")
        if include and scope not in BOUNDARIES:
            raise QgsProcessingException("No verified same-year boundary edition / لا تتوفر حدود موثقة لنفس السنة")
        if include and local and not archive:
            raise QgsProcessingException("Offline counts require a local boundary file when joining")
        dest = Path(self.parameterAsString(parameters,"OUTPUT",context))

        def check():
            check_cancelled(feedback)

        try:
            with collection(dest,check) as stage:
                discovery = None
                retrieval = None
                dynamic = False
                if latest:
                    try:
                        scope,discovery = discover(scope,EDITIONS,stage,check)
                        dynamic = scope[0]=="IRL" and discovery.get("latest") is not None
                    except (GeoError,json.JSONDecodeError,KeyError,TypeError,IndexError):
                        discovery = dict(status="unavailable",requested=scope[2],latest=None)
                        feedback.pushWarning("Catalogue unavailable or malformed. Using the selected fixed edition.")
                    if scope[0]!="IRL":
                        publisher,url,digest,name = EDITIONS[scope]
                raw = stage/name
                if local:
                    with open(local,"rb") as stream:
                        data = stream.read(4*MB+1)
                    if len(data)>4*MB:
                        raise ValueError("Unexpected size")
                    raw.write_bytes(data)
                elif scope[0]=="EGY":
                    raw.write_bytes("".join(f"EG-{k},{v}\n" for k,v in CAPMAS.items()).encode("ascii"))
                    feedback.pushWarning(label("Bundled CAPMAS counts. The PDF is a separate reference.",
                                               "الأرقام محفوظة محليًا وملف المرجع منفصل"))
                elif not dynamic:
                    throttled = bool(discovery and discovery.get("status") == "throttled")
                    retrieval = verified(url,raw,digest,check,4*MB,cache_only=throttled)
                if dynamic:
                    digest = filehash(raw,check)
                    values = irish(json.loads(raw.read_bytes()),scope[2])[1]
                else:
                    values = counts(raw,scope,check)
                with (stage/"counts.csv").open("w",newline="",encoding="utf-8") as stream:
                    writer = csv.writer(stream)
                    writer.writerow(["code","year","official","worldpop","ghsl","gpw"])
                    for code,value in sorted(values.items()):
                        writer.writerow([code,scope[2],value,"","",""])
                report = dict(scope=scope,publisher=publisher,url=url,sha256=digest,raw=name,
                              offline=bool(local) or scope[0]=="EGY",regions=len(values),csv_sha256=filehash(stage/"counts.csv",check))
                if retrieval:
                    report["retrieval"] = retrieval
                if scope[0]=="GB-SCT":
                    report["rounded_to"] = 100
                    feedback.pushWarning("NRS first results rounded to the nearest 100.")
                if scope[0] in COUNTRIES:
                    report["coverage"] = "national census total only, UN DYB 2025 Table 3"
                    feedback.pushWarning(f"UN yearbook census reference year {scope[2]}. Later results may exist.")
                if discovery and discovery.get("status")=="calendar behind edition":
                    feedback.pushWarning("Calendar predates verified census. Retained the selected edition.")
                if discovery and discovery.get("status")=="newer signal requires review":
                    feedback.pushWarning("Newer calendar entry needs coverage review. Exported the dated archive only.")
                report["freshness"] = "fixed edition"
                if discovery:
                    if discovery.get("latest") is None:
                        report["freshness"] = "unknown"
                        feedback.pushWarning(label(f"Freshness unknown. Selected archive only ({scope[2]}).",
                                                   f"حداثة البيانات غير مؤكدة. نسخة مؤرخة فقط ({scope[2]})."))
                    else:
                        if discovery.get("status") == "UNSD calendar match":
                            report["freshness"] = "UNSD calendar match"
                            feedback.pushWarning(label("CAPMAS unavailable. Census year checked against UNSD.",
                                                       "تعذر فهرس الجهاز. تم التحقق من سنة التعداد من تقويم الأمم المتحدة."))
                        else:
                            report["freshness"] = "publisher catalogue match"
                    report["discovery"] = discovery
                if scope[0]=="EGY":
                    report.update(transcribed=True,publication="Egypt in Figures 2018 p.24")
                    if not local:
                        report["document"] = (dict(status="unavailable") if
                            discovery and discovery.get("status")=="throttled" else egypt_publication(stage,check))
                        if report["document"]["status"]=="unavailable":
                            feedback.pushWarning(label("Publication unavailable. Used verified local counts.",
                                                       "تعذّر تنزيل المرجع. استُخدمت أرقام التعداد المحلية المراجعة."))
                if include:
                    report["boundaries"] = attach(stage,scope,values,Path(archive) if archive else None,
                                                   context.transformContext(),check)
                    if scope[0]=="EGY":
                        feedback.pushWarning(label("Third-party mirror of 2017 boundaries. See repair log.",
                                                   "نسخة خارجية لحدود 2017. راجع سجل إصلاح الأشكال."))
                for source in (report,report.get("boundaries",{})):
                    if source.get("retrieval",{}).get("mode")=="alternative":
                        feedback.pushWarning("Verified alternate publisher route / مسار بديل موثق")
                    if source.get("retrieval",{}).get("mode")=="verified-cache":
                        report["freshness"] = "verified historical copy"
                        feedback.pushWarning("Live source unavailable or changed. Recovered verified fixed copy.")
                (stage/"source.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
        except (ValueError,OSError,KeyError,TypeError,IndexError,csv.Error,zipfile.BadZipFile) as exc:
            raise QgsProcessingException(str(exc)) from exc
        result = dict(OUTPUT=str(dest),RAW=str(dest/name),CSV=str(dest/"counts.csv"),JSON=str(dest/"source.json"))
        if include:
            result["GPKG"] = str(dest/"data.gpkg")
        return result
