"""Fixed census editions, verified before parsing or joining."""
import csv
import io
import json
import zipfile
from pathlib import Path

from qgis.core import (QgsProcessingAlgorithm, QgsProcessingException, QgsProcessingOutputFile,
                       QgsProcessingParameterEnum, QgsProcessingParameterFile,
                       QgsProcessingParameterFolderDestination)

from .census_table import US_URL, US_TABLE
from .geo_store import MB, filehash, transfer
from .pages import collection
from .service_workflow import check_cancelled, label
from .source_algorithm import ITER, INEGI

BR = "https://apisidra.ibge.gov.br/values/t/4714/n3/all/v/93/p/2022"
EDITIONS = {
    ("USA",1,2010): ("US Census Bureau", US_URL, US_TABLE, "states.csv"),
    ("BRA",1,2022): ("IBGE SIDRA", BR,
                     "3bffd8eef8d0ca97edf33d3d46b55a672a019ec9a3b287ec73ad6da61d037a0a", "ibge.json"),
    ("MEX",2,2020): ("INEGI Ciudad de México", ITER,
                     "45b70f15f12564eeb5593ebb1b4ad0968d75896cef2d5888098bc0ff4259af27", "iter.zip")
}


def counts(path, scope, check):
    if scope not in EDITIONS or filehash(path,check) != EDITIONS[scope][2]:
        raise ValueError("Unrecognized national census edition or checksum")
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
        self.addParameter(QgsProcessingParameterFolderDestination("OUTPUT",label("New folder","مجلد جديد")))
        for key in ("RAW","CSV","JSON"):
            self.addOutput(QgsProcessingOutputFile(key,key))

    def processAlgorithm(self, parameters, context, feedback):
        scope = list(EDITIONS)[self.parameterAsEnum(parameters,"EDITION",context)]
        publisher,url,digest,name = EDITIONS[scope]
        local = self.parameterAsFile(parameters,"LOCAL",context)
        dest = Path(self.parameterAsString(parameters,"OUTPUT",context))

        def check():
            check_cancelled(feedback)

        try:
            with collection(dest,check) as stage:
                raw = stage/name
                if local:
                    with open(local,"rb") as stream:
                        data = stream.read(4*MB+1)
                    if len(data)>4*MB:
                        raise ValueError("Unexpected size")
                    raw.write_bytes(data)
                else:
                    transfer(url,raw,check,lambda *_:check(),limit=4*MB)
                values = counts(raw,scope,check)
                with (stage/"counts.csv").open("w",newline="",encoding="utf-8") as stream:
                    writer = csv.writer(stream)
                    writer.writerow(["code","year","official","worldpop","ghsl","gpw"])
                    for code,value in sorted(values.items()):
                        writer.writerow([code,scope[2],value,"","",""])
                report = dict(scope=scope,publisher=publisher,url=url,sha256=digest,raw=name,
                              offline=bool(local),regions=len(values),csv_sha256=filehash(stage/"counts.csv",check))
                (stage/"source.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
        except (ValueError,OSError,KeyError,csv.Error,zipfile.BadZipFile) as exc:
            raise QgsProcessingException(str(exc)) from exc
        return dict(OUTPUT=str(dest),RAW=str(dest/name),CSV=str(dest/"counts.csv"),JSON=str(dest/"source.json"))
