"""Select a year-matched pair from pinned or explicitly reviewed local sources."""
import csv
import json
import re
from pathlib import Path

from qgis.PyQt.QtCore import QMetaType
from .resilience import monitored
from qgis.core import (QgsFeatureRequest, QgsField, QgsProcessingAlgorithm, QgsProcessingException,
                       QgsProcessingOutputFile, QgsProcessingParameterBoolean, QgsProcessingParameterFile,
                       QgsProcessingParameterFolderDestination, QgsProcessingParameterNumber,
                       QgsProcessingParameterString, QgsVariantUtils, QgsVectorLayer, edit)

from .census_table import CAPMAS, CAPMAS_URL
from .geo_import import save, vector
from .geo_store import filehash
from .pages import collection
from .population_accuracy import read_counts
from .service_workflow import check_cancelled, label
from .source_choice import choose, winner
from .thematic import plan, read

MEXICO = ("MEX",2,2020)
ARCHIVES = {"685b912f5458138a70726cff41aff828473e14264c43289d3b21f86a9df00320",
            "b0455fa211a568031a1cc893416be3a2639312dd87ba96c6c6b3742b606722ac"}
INEGI = {f"09{i:03}":v for i,v in enumerate((
    432205,614447,217686,1173351,404695,1835486,247622,152685,759137,
    392313,699928,442178,434153,545884,414470,443704),2)}
ITER = "https://www.inegi.org.mx/contenidos/programas/ccpv/2020/datosabiertos/iter/iter_09_cpv2020_csv.zip"


def local(root, name):
    path = Path(name)
    if path.is_absolute() or ".." in path.parts or "|" in name:
        raise ValueError("Use local relative paths")
    p = root/path
    if p.is_symlink() or not p.resolve().is_relative_to(root.resolve()) or not p.is_file():
        raise ValueError("Missing or external catalogue file")
    return p


def inspect(root, item, scope, trust, check):
    iso, level, year = scope
    if (item["iso"],item["level"],item["year"]) != scope:
        raise ValueError("Different country, level or edition year")
    path = local(root,item["areas"])
    stamp = filehash(path,check)
    pinned = scope == MEXICO and stamp in ARCHIVES
    if pinned:
        uri = "/vsizip/"+path.resolve().as_posix()+"/conjunto_de_datos/09mun.shp"
        layer = QgsVectorLayer(uri,"INEGI","ogr")
        key, authority = "CVEGEO", "INEGI 09mun"
    else:
        if not trust or not item.get("authority","").strip() or item.get("areas_sha256") != stamp:
            raise ValueError("Boundary authority unconfirmed or checksum mismatch")
        audit = plan(path,check=check)
        if (audit["selected"] != "boundaries" or audit["layer"] != "coverage" or
                any(r[1] != iso or str(r[2]) != str(level) for r in audit["regions"])):
            raise ValueError("Wrong audited geography")
        layer = vector(path,{},check)
        key, authority = "code", item["authority"]
    if not layer.isValid() or layer.fields().indexOf(key) < 0:
        raise ValueError("Invalid region layer")
    codes = set()
    for f in layer.getFeatures():
        check()
        code = str(f[key])
        if (QgsVariantUtils.isNull(f[key]) or not code or code.strip()!=code or code in codes
                or f.geometry().isEmpty() or not f.geometry().isGeosValid()):
            raise ValueError("Invalid or duplicate region")
        codes.add(code)
    if not codes:
        raise ValueError("Empty geography")
    info = dict(areas=str(path),areas_sha256=stamp,authority=authority,pinned=pinned,key=key)
    if pinned:
        rows = {k:dict(official=v) for k,v in INEGI.items()}
        info.update(reference=ITER)
    elif "national" in item:
        from .national import counts, EDITIONS
        raw = local(root,item["national"])
        national = counts(raw,scope,check)
        if not codes <= national.keys() or "table" in item:
            raise ValueError("Use matching official codes and one national source")
        rows = {k:dict(official=national[k]) for k in codes}
        info.update(reference=EDITIONS[scope][1],table=str(raw),table_sha256=EDITIONS[scope][2])
    elif scope == ("EGY",1,2017) and codes <= {"EG-"+k for k in CAPMAS}:
        rows = {k:dict(official=CAPMAS[k[3:]]) for k in codes}
        info.update(reference=CAPMAS_URL)
    else:
        table = local(root,item["table"])
        if not item["reference"].strip() or filehash(table,check) != item["table_sha256"]:
            raise ValueError("Missing reference or changed table")
        rows = read_counts(table,check)[0].get(str(year),{})
        info.update(reference=item["reference"],table=str(table),table_sha256=item["table_sha256"])
    if codes != rows.keys():
        raise ValueError("Population and boundary codes differ")
    info.update(choose(rows,True,check))
    return info,layer,{k:v[info["source"]] for k,v in rows.items()}


def joined(layer,key,values,check):
    result = layer.materialize(QgsFeatureRequest())
    del layer
    with edit(result):
        if result.fields().indexOf("f6_people") >= 0 or not result.addAttribute(QgsField("f6_people",QMetaType.Type.Double)):
            raise ValueError("Cannot add f6_people")
        result.updateFields()
        for f in result.getFeatures():
            check()
            if not result.changeAttributeValue(f.id(),result.fields().indexOf("f6_people"),values[str(f[key])]):
                raise ValueError("Cannot join population")
    return result


def select(catalog, scope, trust, dest, context, check):
    digest = filehash(catalog,check)
    if catalog.suffix.lower()==".zip":
        entries = [dict(areas=catalog.name,iso="MEX",level=2,year=2020)]
    else:
        entries = read(catalog)["candidates"]
    if not isinstance(entries,list) or not 1 <= len(entries) <= 128:
        raise ValueError("Expected 1–128 candidates")
    rejected, accepted = [], []
    footprint = None
    for index,item in enumerate(entries):
        check()
        try:
            info,layer,values = inspect(catalog.parent,item,scope,trust,check)
        except (ValueError,KeyError,TypeError,OSError,AttributeError,csv.Error) as exc:
            rejected.append(dict(index=index,reason=str(exc)))
            continue
        if footprint is not None and values.keys()!=footprint:
            raise ValueError("Different region sets. Use one study area per catalogue")
        footprint = set(values)
        accepted.append(dict(info,index=index))
        del layer
    if not accepted:
        raise ValueError("No eligible source. "+str(rejected[:3]))
    selected = winner(accepted)
    info,layer,values = inspect(catalog.parent,entries[selected["index"]],scope,trust,check)
    if dict(info,index=selected["index"]) != selected:
        raise ValueError("Candidate changed")
    result = joined(layer,info["key"],values,check)
    del layer
    with collection(dest,check) as stage:
        meta = {}
        stats = save(result,stage,{},meta,context,check)
        if stats["written"] != len(values) or stats["invalid"] or stats["empty"]:
            raise ValueError("Invalid output geometry")
        del result
        for key in ("areas","table"):
            if key in info and filehash(Path(info[key]),check) != info[key+"_sha256"]:
                raise ValueError("Input changed")
        if filehash(catalog,check) != digest:
            raise ValueError("Catalogue changed")
        report = dict(scope=scope,selected=selected,eligible=accepted,rejected=rejected,
                      catalog_sha256=digest,output_sha256=meta["sha256"])
        (stage/"selection.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    return selected


class SourceChoice(QgsProcessingAlgorithm):
    def name(self):
        return "select_population_source"

    def displayName(self):
        return label("Select population and official boundaries", "اختيار السكان والحدود الرسمية")

    def group(self):
        return label("Global atlas data", "بيانات الأطلس العالمي")

    def groupId(self):
        return "globalatlas"

    def createInstance(self):
        return SourceChoice()

    def shortHelpString(self):
        return label("Use a reviewed local catalogue or the INEGI 2020 Mexico City archive. "
                     "The selected population is in f6_people. No network requests.",
                     "اختر فهرسًا محليًا أو أرشيف مكسيكو سيتي 2020. النتيجة في حقل f6_people دون اتصال بالإنترنت.")

    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterFile("CATALOG",label("Catalogue JSON or INEGI ZIP","فهرس JSON أو أرشيف INEGI")))
        self.addParameter(QgsProcessingParameterString("ISO",label("Country ISO3","كود الدولة الثلاثي")))
        self.addParameter(QgsProcessingParameterNumber("LEVEL",label("Administrative level","المستوى الإداري"),
                          type=QgsProcessingParameterNumber.Integer,minValue=0,maxValue=5,defaultValue=1))
        self.addParameter(QgsProcessingParameterNumber("YEAR",label("Target year","السنة"),
                          type=QgsProcessingParameterNumber.Integer,minValue=1000,maxValue=9999,defaultValue=2020))
        self.addParameter(QgsProcessingParameterBoolean("REVIEWED",label(
            "I verified local authorities, years and references","راجعت الجهات الرسمية والسنوات ومصادر التعداد"),defaultValue=False))
        self.addParameter(QgsProcessingParameterFolderDestination("OUTPUT",label("New folder","مجلد جديد")))
        self.addOutput(QgsProcessingOutputFile("GPKG","GeoPackage"))
        self.addOutput(QgsProcessingOutputFile("JSON","JSON"))

    @monitored
    def processAlgorithm(self, parameters, context, feedback):
        iso = self.parameterAsString(parameters,"ISO",context).strip().upper()
        if not re.fullmatch("[A-Z]{3}",iso):
            raise QgsProcessingException("Expected ISO3")
        scope = (iso,self.parameterAsInt(parameters,"LEVEL",context),self.parameterAsInt(parameters,"YEAR",context))
        dest = Path(self.parameterAsString(parameters,"OUTPUT",context))
        try:
            chosen = select(Path(self.parameterAsFile(parameters,"CATALOG",context)),scope,
                            self.parameterAsBool(parameters,"REVIEWED",context),dest,
                            context.transformContext(),lambda:check_cancelled(feedback))
        except QgsProcessingException:
            raise
        except (ValueError,TypeError,KeyError,RuntimeError,OSError,csv.Error) as exc:
            message = str(exc)
        else:
            if not chosen["pinned"]:
                feedback.pushWarning(label("Local authority confirmed by operator","الجهة الرسمية مؤكدة من المستخدم"))
            if chosen["source"] != "official":
                feedback.pushWarning(label("Model estimate from incomplete reference series","تقدير نموذجي مبني على بيانات مرجعية غير مكتملة"))
            return dict(OUTPUT=str(dest),GPKG=str(dest/"data.gpkg"),JSON=str(dest/"selection.json"))
        raise QgsProcessingException(message)
