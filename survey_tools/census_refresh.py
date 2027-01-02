"""Discover published vintages, never infer a census from a release date."""
import json
import re
import zipfile
from tempfile import TemporaryDirectory
from pathlib import Path
from .capmas_catalog import SEARCH, catalogue

from .census_global import CALENDAR, NOMIS, NRS, COUNTRIES, catalogue_year
from .geo_store import filehash, transfer, MB, NetworkError, PermanentError, Throttled

IRELAND = "https://ws.cso.ie/public/api.restful/PxStat.Data.Cube_API.ReadDataset/F1001/JSON-stat/2.0/en"
CATALOGS = {
    "USA":"https://api.census.gov/data.json",
    "BRA":"https://servicodados.ibge.gov.br/api/v3/agregados/4714/periodos",
    "EGY":SEARCH+"1",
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
    latest = max(map(study_year, years))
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


def failure_info(exc):
    if isinstance(exc, Throttled):
        return dict(status="throttled", http=exc.diagnostic["http"], retry_after=exc.seconds)
    if isinstance(exc, PermanentError):
        return dict(status="permanent", http=exc.http)
    if isinstance(exc, NetworkError):
        return dict(status="temporary", http=exc.diagnostic["http"])
    return dict(status="catalogue unavailable")


def study_year(value):
    if type(value) not in (int, str) or not re.fullmatch("[0-9]{4}", str(value)) or int(value)<1800:
        raise ValueError("Invalid census vintage")
    return int(value)


def discover(scope, editions, stage, check):
    """Recover the explicitly selected scope only. Never guess a replacement year."""
    try:
        return _discover(scope, editions, stage, check)
    except (ValueError, TypeError, KeyError, IndexError, AttributeError, OverflowError, RecursionError) as exc:
        check()
        return scope, dict(requested=scope[2], latest=None, catalog=CATALOGS.get(scope[0]),
                           **failure_info(exc))


def _discover(scope,editions,stage,check):
    iso,level,year = scope
    url = CATALOGS.get(iso)
    if not url:
        raise ValueError("No live edition catalogue for this country. Select a fixed edition.")
    with TemporaryDirectory(dir=stage) as folder:
        if iso == "EGY":
            result = catalogue(Path(folder), transfer, check, failure_info)
            result["requested"] = year
            if result.get("status") == "temporary" and result.get("observed") is None:
                from .capmas_catalog import calendar_fallback
                return scope, calendar_fallback(Path(folder), result, year, transfer, check, failure_info)
            if result["latest"] != year:
                result["latest"] = None
            return scope, result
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
            latest = max(study_year(r["c_vintage"]) for r in data["dataset"] if r.get("c_dataset")==["dec","pl"])
        elif iso=="BRA":
            latest = max(study_year(row["id"]) for row in data)
        else:
            latest,_ = irish(data)

        target = (iso,level,latest)
        if latest<year or not 1800<=latest<=9999 or (target not in editions and iso!="IRL"):
            return scope, dict(requested=year, latest=None, observed=latest, catalog=url,
                               status="edition review required", sha256=filehash(path,check))
        receipt = dict(requested=year,latest=latest,catalog=url,sha256=filehash(path,check))
        if iso == "IRL":
            path.rename(stage/"cso.json")
        return target,receipt
