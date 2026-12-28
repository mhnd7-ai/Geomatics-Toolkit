"""Discover published vintages, never infer a census from a release date."""
import json
import re
import zipfile
from tempfile import TemporaryDirectory
from pathlib import Path
from urllib.parse import quote

from .census_global import CALENDAR, NOMIS, NRS, COUNTRIES, catalogue_year
from .geo_store import filehash, transfer, MB

IRELAND = "https://ws.cso.ie/public/api.restful/PxStat.Data.Cube_API.ReadDataset/F1001/JSON-stat/2.0/en"
CATALOGS = {
    "USA":"https://api.census.gov/data.json",
    "BRA":"https://servicodados.ibge.gov.br/api/v3/agregados/4714/periodos",
    "EGY":"https://www.capmas.gov.eg:8080/api/Publication/Search?keyWord="+quote("تعداد السكان")+"&PageSize=50&CurrentPage=1",
    "IRL":IRELAND,
    "GBR":NOMIS, "GB-NIR":CALENDAR, "GB-SCT":NRS, "MEX":CALENDAR,
    **{iso:CALENDAR for iso in COUNTRIES},
}


def irish(data,year=None):
    ids = ["STATISTIC","TLIST(A1)","C02779V03348","C02199V02655"]
    if data["id"]!=ids:
        raise ValueError("Unexpected CSO dataset")
    series,years,codes,sex = [data["dimension"][k]["category"]["index"] for k in ids]
    if (series!=["F1001C01"] or codes!=["-"]+[f"{i:02}" for i in range(1,27)]
            or sex!=["-","1","2"] or len(data["value"])!=81*len(years)
            or len(set(years))!=len(years)):
        raise ValueError("CSO census dimensions changed")
    latest = max(map(int,years))
    year = latest if year is None else year
    offset = years.index(str(year))*81
    values = {}
    for i,code in enumerate(codes):
        n,m,f = data["value"][offset+i*3:offset+i*3+3]
        if any(type(x) not in (int,float) or not 0<x<100000000 or int(x)!=x for x in (n,m,f)) or n!=m+f:
            raise ValueError("Invalid CSO totals")
        values[code] = int(n)
    total = values.pop("-")
    if sum(values.values())!=total or (year==2022 and total!=5149139):
        raise ValueError("County totals differ from national population")
    return latest,values


def us2020(path):
    # Only the byte-pinned Table 2 workbook. State rows are in FIPS order.
    with zipfile.ZipFile(path) as archive:
        xml = archive.read("xl/worksheets/sheet1.xml")
    fields = {int(i):int(n) for i,n in re.findall(rb'<c r="B([0-9]+)"[^>]*><v>([0-9]+)</v>',xml)}
    codes = [f"{i:02}" for i in range(1,57) if i not in (3,7,14,43,52)]
    values = {code:fields[row] for row,code in enumerate(codes,5)}
    if sum(values.values())!=331449281 or fields[57]!=3285874:
        raise ValueError("US resident population control failed")
    values["72"] = fields[57]
    return values


def discover(scope,editions,stage,check):
    iso,level,year = scope
    url = CATALOGS.get(iso)
    if not url:
        raise ValueError("No live edition catalogue for this country. Select a fixed edition.")
    with TemporaryDirectory(dir=stage) as folder:
        path = Path(folder)/"catalog.json"
        transfer(url,path,check,lambda *_:check(),limit=16*MB)
        if url in (CALENDAR,NOMIS,NRS):
            observed = catalogue_year(iso,path)
            status = "edition found"
            if observed>year:
                status = "newer signal requires review"
            elif observed<year:
                status = "calendar behind edition"
            return scope,dict(requested=year,latest=year if observed==year else None,catalog=url,observed=observed,
                              status=status,
                              sha256=filehash(path,check))
        data = json.loads(path.read_bytes())
        if iso=="USA":
            latest = max(int(r["c_vintage"]) for r in data["dataset"] if r.get("c_dataset")==["dec","pl"])
        elif iso=="BRA":
            latest = max(int(row["id"]) for row in data)
        elif iso=="EGY":
            if data["page"]["totalPages"]!=1:
                raise ValueError("CAPMAS search incomplete")
            latest = max(int(r["publicationDetail"]["year"]) for r in data["data"]
                         if "النتائج النهائية لتعداد السكان" in r["name"])
        else:
            latest,_ = irish(data)
            path.rename(stage/"cso.json")
            path = stage/"cso.json"
        target = (iso,level,latest)
        if latest<year or not 1800<=latest<=9999 or (target not in editions and iso!="IRL"):
            raise ValueError(f"Publisher reports {latest}. Edition review required.")
        return target,dict(requested=year,latest=latest,catalog=url,sha256=filehash(path,check))
