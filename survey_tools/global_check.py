"""Optional national context for a health atlas. No allocation to local areas."""
import csv
import gzip
import zlib
import json
from datetime import date
from decimal import Decimal, InvalidOperation

from .health_data import ISO, number, retrieve, series, WHO
from .stat_offices import OFFICES, PORTALS

WPP = ("https://population.un.org/wpp/assets/Excel%20Files/1_Indicator%20(Standard)/"
       "CSV_FILES/WPP2024_TotalPopulationBySex.csv.gz")


EU = dict(zip("AUT BEL BGR HRV CYP CZE DNK EST FIN FRA DEU GRC HUN IRL ITA LVA LTU LUX MLT NLD POL PRT ROU SVK SVN ESP SWE".split(),
              "AT BE BG HR CY CZ DK EE FI FR DE EL HU IE IT LV LT LU MT NL PL PT RO SK SI ES SE".split()))


def january(path, geo):
    data = json.loads(path.read_bytes())
    dims = data["dimension"]
    filters = dict(freq="A", unit="NR", age="TOTAL", sex="T", geo=geo)
    times = dims["time"]["category"]["index"]
    if (data["source"] != "ESTAT" or data["id"] != [*filters, "time"] or
            data["size"] != [1]*5+[len(times)] or sorted(times.values()) != list(range(len(times))) or
            any(dims[k]["category"]["index"] != {v:0} for k,v in filters.items())):
        raise ValueError("Unexpected January population slice")
    return {int(y): number(data["value"][str(i)], True)
            for y,i in times.items() if str(i) in data["value"]}


def wpp(path, iso, check):
    result = {}
    try:
        with gzip.open(path, "rt", encoding="utf-8-sig") as stream:
            for i, row in enumerate(csv.DictReader(stream)):
                if i % 1000 == 0:
                    check()
                if i > 1000000:
                    raise ValueError("Oversized WPP extract")
                if (row["ISO3_code"] == iso if iso else row["ISO3_code"] in ISO) and row["Variant"] == "Medium":
                    year = int(row["Time"])
                    if iso is None:
                        year = (row["ISO3_code"], year)
                    count = Decimal(row["PopTotal"]) * 1000
                    if count != count.to_integral_value() or year in result:
                        raise ValueError("Invalid population")
                    result[year] = number(int(count), True)
    except (OSError, zlib.error, EOFError, InvalidOperation) as exc:
        raise ValueError("Invalid compressed population table") from exc
    return result


def hospitals(path, iso):
    result = {}
    with path.open(encoding="utf-8-sig") as stream:
        for row in csv.DictReader(stream):
            if (row["REF_AREA"] != iso or row["MEASURE"] != "H" or
                    row["UNIT_MEASURE"] != "HSPTL" or row["OWNERSHIP_TYPE"] != "_T" or
                    row["UNIT_MULT"] not in ("", "0") or
                    any(row[k] != "_Z" for k in ("STATISTICAL_OPERATION", "HEALTH_FUNCTION",
                        "CARE_TYPE", "MEDICAL_TECH", "HEALTH_CARE_PROVIDER"))):
                raise ValueError("Unexpected OECD dimension")
            if row["OBS_VALUE"]:
                year = int(row["TIME_PERIOD"])
                if year in result:
                    raise ValueError("Duplicate OECD year")
                result[year] = number(int(row["OBS_VALUE"]), True)
    return result


def education(path, iso):
    result = {}
    for row in json.loads(path.read_bytes())["records"]:
        if row["geoUnit"] != iso or row["indicatorId"] != "GER.1" or row["magnitude"]:
            raise ValueError("Unexpected UIS dimension")
        if row["value"] is not None:
            year = int(row["year"])
            if year in result:
                raise ValueError("Duplicate UIS year")
            result[year] = number(row["value"])
    return result


def verify(cache, iso, check, through=None):
    if iso not in ISO:
        raise ValueError("Unknown ISO3")
    through = date.today().year if through is None else through
    failures, latest, history = [], {}, {}

    def load(name, unit, url, kind, parse):
        def validate(path):
            values = {y: v for y, v in parse(path).items() if 1900 <= y <= through}
            if not values:
                raise ValueError("No observation in period")
            return values

        values, receipt = retrieve(cache, [(url, kind, validate)], failures, check)
        if values:
            history[name] = values
            year = max(values)
            latest[name] = dict(year=year, value=values[year], unit=unit, evidence=receipt,
                                age_years=through-year, terms="Check publisher terms before redistribution")

    def observations(path, code, bank):
        values = series(path, code, {iso}, 0, bank, bank, check)
        return {y: v for (_, y), v in values.items()}

    load("WorldBank", "people", f"https://api.worldbank.org/v2/country/{iso}/indicator/"
         "SP.POP.TOTL?format=json&per_page=100", "json", lambda p: observations(p, "SP.POP.TOTL", True))
    load("UN_WPP2024", "people", WPP, "wpp", lambda p: wpp(p, iso, check))
    load("WHO", "beds/10000", WHO+f"WHS6_102?$filter=SpatialDim%20eq%20%27{iso}%27",
         "json", lambda p: observations(p, "WHS6_102", False))
    load("OECD", "hospitals", "https://sdmx.oecd.org/public/rest/v1/data/OECD.ELS.HD,"
         f"DSD_HEALTH_REAC_HOSP@DF_HOSP,1.1/{iso}.H.HSPTL.._T....?format=csvfile",
         "hospitals", lambda p: hospitals(p, iso))
    load("UIS", "primary gross enrolment %", "https://api.uis.unesco.org/api/public/data/"
         f"indicators?indicator=GER.1&geoUnit={iso}&start=2020", "json", lambda p: education(p, iso))
    if iso in EU:
        load("Eurostat", "people on 1 January", "https://ec.europa.eu/eurostat/api/dissemination/"
             f"statistics/1.0/data/demo_pjan?lang=en&age=TOTAL&sex=T&geo={EU[iso]}&lastTimePeriod=5",
             "json", lambda p: january(p, EU[iso]))
    if "UN_WPP2024" in latest:
        latest["UN_WPP2024"]["projection"] = latest["UN_WPP2024"]["year"] >= 2024
    common = history.get("WorldBank", {}).keys() & history.get("UN_WPP2024", {}).keys()
    comparison = None
    if common:
        y = max(common)
        a, b = history["WorldBank"][y], history["UN_WPP2024"][y]
        comparison = dict(year=y, bank=a, wpp=b, projection=y >= 2024,
                          independent=False, absolute_difference=abs(a-b),
                          difference_pct_of_wpp=100*abs(a-b)/b if b else None)
    return dict(iso=iso, through=through, national_only=True, latest=latest, failures=failures,
                population_source=next((k for k in ("WorldBank","UN_WPP2024") if k in latest), None),
                population_comparison=comparison, provider_availability_pct=100*len(latest)/(5+int(iso in EU)),
                reference_only={k:["https://"+v for v in values] for k,values in PORTALS.items()})


def tables(path, check):
    """Read structured, trusted local releases only. No OCR or formula evaluation."""
    if path.stat().st_size > 16*1024**2:
        raise ValueError("Reference table too large")
    suffix = path.suffix.lower()
    if suffix == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as stream:
            yield from csv.DictReader(stream)
        return
    if suffix == ".xlsx":
        import zipfile
        from openpyxl import load_workbook
        with zipfile.ZipFile(path) as z:
            if sum(i.file_size for i in z.infolist()) > 64*1024**2:
                raise ValueError("Workbook too large")
        book = load_workbook(path, read_only=True, keep_links=False)
        try:
            rows = book.active.values
            keys = next(rows, ())
            for row in rows:
                yield dict(zip(keys, row))
        finally:
            book.close()
        return
    if suffix == ".pdf":
        import pdfplumber
        with pdfplumber.open(path) as doc:
            for page in doc.pages:
                check()
                for table in page.extract_tables():
                    for row in table[1:]:
                        yield dict(zip(table[0], row))
        return
    raise ValueError("Expected CSV, XLSX or ruled PDF")


def reconcile(path, iso, report, check):
    from .geo_store import filehash
    rows, seen = [], set()
    units = {"people": "WorldBank", "hospitals": "OECD"}
    for i, row in enumerate(tables(path, check)):
        check()
        if i >= 100000:
            raise ValueError("Too many reference rows")
        if row["iso"] != iso:
            continue
        year, count = int(str(row["year"])), number(int(str(row["count"])), True)
        unit, source, family = row["unit"], row["source"], row["family"]
        key = (year, unit, family)
        if (key in seen or unit not in units or not source or not family or
                not row["license"] or not 1900 <= year <= report.get("through", date.today().year)):
            raise ValueError("Invalid reference or repeated source family")
        seen.add(key)
        rows.append(dict(year=year, unit=unit, value=count, source=source, family=family,
                         license=row["license"]))
    if not rows:
        raise ValueError("No matching national totals")
    comparisons = []
    groups = {}
    for r in rows:
        group = groups.setdefault((r["year"], r["unit"]), {})
        if len(group) >= 20:
            raise ValueError("Too many source families")
        group[r["family"]] = r["value"]
    for (year, unit), group in groups.items():
        provider = units[unit]
        obs = report.get("latest", {}).get(provider)
        if obs and obs["year"] == year:
            group.setdefault(provider, obs["value"])
        for a in group:
            for b in group:
                if a < b:
                    comparisons.append(dict(year=year, unit=unit, families=[a,b],
                                            difference=abs(group[a]-group[b])))
    return dict(sha256=filehash(path,check), rows=rows, comparisons=comparisons,
                independence="Family labels supplied by importer. Check shared upstream sources.")
