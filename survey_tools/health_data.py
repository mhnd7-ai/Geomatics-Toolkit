"""Public aggregate health observations only. Never allocate national data to districts."""
import csv
from fractions import Fraction
import math
import json
import re
import zipfile

from .geo_store import GeoError, Throttled, NetworkError, filehash
from .resilience import record
from .geo_store import MY_CATALOGUE
from .malaysia_edition import DIGEST, STATES, projection

WHO = "https://ghoapi.azureedge.net/api/"
BANK = "https://api.worldbank.org/v2/country/all/indicator/{}?format=json&per_page=20000"
SERIES = {
    "doctors": ("HWF_0002", None),
    "nurses_midwives": ("HWF_0007", None),
    "doctors_rate": ("HWF_0001", "SH.MED.PHYS.ZS"),
    "nurses_midwives_rate": ("HWF_0006", "SH.MED.NUMW.P3"),
    "beds_rate": ("WHS6_102", "SH.MED.BEDS.ZS"),
}
MOH = "https://storage.data.gov.my/healthcare/hospital_beds.csv"
MY_PARQUET = "https://storage.data.gov.my/healthcare/hospital_beds.parquet"
MY_API = "https://api.data.gov.my/data-catalogue?id=hospital_beds"
DOSM = "https://storage.dosm.gov.my/population/population_state.csv"
CBP = {2010: "2fbe50784a554e6161e0b64d0266e6476afafe8762306f332a70b8ec2787aee7",
       2020: "d3643115a193b74cf88e2bc6456aef553594992e0371bddeb298ca68a4768b95"}
SECTORS = {"622///": "hospitals", "6214//": "outpatient_centers", "446110": "pharmacies_drugstores"}
UNITS = {**dict.fromkeys((*SECTORS.values(), "clinics", "pharmacies"), "sites"),
         "doctors": "people", "nurses": "people", "nurses_midwives": "people", "beds": "beds"}


def number(x, integer=False):
    if type(x) not in (int, float) or not 0 <= x <= 2**53-1 or (integer and int(x) != x):
        raise ValueError("Invalid health value")
    return int(x) if integer else x


def metrics(count, population, target=None):
    if count is None or population is None or number(population, True) == 0:
        return None, None
    n = number(count, True)
    pop = number(population, True)
    balance = None
    if target is not None:
        if number(target) > 100000:
            raise ValueError("Target outside planning range")
        required = Fraction(str(target)) * pop / 10000
        balance = n - math.ceil(required)
    return n * 10000 / pop, balance


def retrieve(cache, routes, failures, check):
    for index, (url, kind, parse) in enumerate(routes):
        check()
        try:
            parsed = []

            def validate(path):
                try:
                    parsed.append(parse(path))
                except (ValueError, KeyError, TypeError, IndexError, AttributeError, csv.Error,
                        zipfile.BadZipFile, OverflowError, RecursionError) as exc:
                    raise GeoError("Unusable health series") from exc

            read = getattr(cache, "read_series", cache.fetch)
            with read(url, kind, check, validate=validate) as (_, info):
                if index:
                    record("health", "recovered_alternative")
                return parsed[-1], dict(url=url, alternative=bool(index),
                    **{k: info.get(k) for k in ("cache","retrieved","sha256","stale")})
        except GeoError as exc:
            cause = "throttled" if isinstance(exc, Throttled) else "network" if isinstance(exc, NetworkError) else "unavailable"
            if "circuit" in str(exc).lower():
                cause = "circuit_open"
            elif "offline" in str(exc).lower():
                cause = "offline"
            elif isinstance(exc.__cause__, (ValueError, KeyError, TypeError)):
                cause = "invalid_schema_or_edition"
            failures.append(dict(url=url, reason=cause))
    return None, None


def series(path, code, countries, year, bank, count, check):
    data = json.loads(path.read_bytes())
    if bank:
        meta, rows = data
        if meta["pages"] != 1 or meta["total"] != len(rows):
            raise ValueError("Partial response")
    else:
        if "@odata.nextLink" in data:
            raise ValueError("Partial response")
        rows = data["value"]
    result = {}
    for i, r in enumerate(rows):
        if i % 256 == 0:
            check()
        if bank:
            if r["indicator"]["id"] != code:
                raise ValueError("Unexpected series")
            iso, date, value = r["countryiso3code"], r["date"], r["value"]
        else:
            if r["IndicatorCode"] != code:
                raise ValueError("Unexpected series")
            if r["SpatialDimType"] != "COUNTRY" or r["TimeDimType"] != "YEAR" or any(
                    r.get(k) is not None for k in ("Dim1","Dim2","Dim3")):
                continue
            iso, date, value = r["SpatialDim"], r["TimeDim"], r["NumericValue"]
        if iso not in countries or value is None:
            continue
        if not re.fullmatch("[12][0-9]{3}", str(date)):
            raise ValueError("Invalid year")
        date = int(date)
        if year and year != date:
            continue
        value = number(value, count)
        if (iso,date) in result:
            raise ValueError("Ambiguous series")
        result[iso,date] = value * (10 if bank and not count else 1)
    if not rows:
        raise ValueError("Empty series")
    return result


TITLES = {
    "doctors": "Medical doctors (number)",
    "nurses_midwives": "Nursing and midwifery personnel (number)",
    "doctors_rate": "Medical doctors (per 10,000)",
    "nurses_midwives_rate": "Nursing and midwifery personnel (per 10,000)",
    "beds_rate": "Hospital beds (per 10 000 population)",
}


def catalogue(path):
    obj = json.loads(path.read_bytes())
    if "@odata.nextLink" in obj or not obj["value"]:
        raise ValueError("Incomplete WHO index")
    titles = {}
    for r in obj["value"]:
        if r["Language"] == "EN":
            titles.setdefault(" ".join(r["IndicatorName"].split()),set()).add(r["IndicatorCode"])
    found = {}
    for name, title in TITLES.items():
        candidates = titles.get(title,set())
        if len(candidates)==1:
            code = next(iter(candidates))
            if re.fullmatch("[A-Z0-9_]{2,48}",code):
                found[name] = code
    if not found:
        raise ValueError("Unknown catalogue")
    return found


def global_health(cache, countries, year, check):
    failures, rows, missing = [], [], []
    if not countries or set(countries)-ISO:
        raise ValueError("Expected ISO country codes")
    index, receipt = retrieve(cache, [(WHO+"Indicator","json",catalogue)], failures, check)
    for name, (who, bank) in SERIES.items():
        if index is not None:
            who = index.get(name)
        pending = set(countries)
        for code in (who, bank):
            if not code or not pending:
                continue
            alt = code == bank
            url = BANK.format(code) if alt else WHO + code
            def parse(path):
                return series(path, code, pending, year, alt, not bank, check)
            data, info = retrieve(cache, [(url, "json", parse)], failures, check)
            if not data:
                continue
            for iso in sorted(pending):
                dates = [d for c,d in data if c == iso]
                if dates:
                    date = max(dates)
                    pending.remove(iso)
                    rows.append(dict(area=iso, year=date, indicator=name, value=data[iso,date],
                                     unit="per 10000" if bank else "people", source="World Bank" if alt else "WHO",
                                     series=code, evidence=dict(info, alternative=alt)))
                    if alt:
                        record("health", "recovered_alternative")
        missing.extend([iso,name] for iso in sorted(pending))
    return dict(rows=rows, missing=missing, failures=failures, catalogue=receipt, discovered=index)


def malaysia_beds(path, api, check):
    result = {}
    with path.open(encoding="utf-8-sig") as stream:
        for row in (json.load(stream) if api else csv.DictReader(stream)):
            check()
            if row["district"] not in ("All", "All Districts") or row["type"] != "all":
                continue
            year, area = row["date"], row["state"]
            if not re.fullmatch(r"[0-9]{4}-01-01", year) or not str(row["beds"]).isdecimal():
                raise ValueError("Invalid record")
            values = result.setdefault(int(year[:4]), {})
            if area in values:
                raise ValueError("Duplicate state")
            values[area] = int(row["beds"])
    for values in result.values():
        if set(values) != {*STATES, "Malaysia"} or values.pop("Malaysia") != sum(values.values()):
            raise ValueError("Incomplete MOH totals")
    if not result:
        raise ValueError("Missing MOH data")
    return result


def malaysia_population(path, check):
    result = {}
    with path.open(encoding="utf-8-sig") as stream:
        for i,row in enumerate(csv.DictReader(stream)):
            if i % 500 == 0:
                check()
            if (row["sex"],row["age"],row["ethnicity"]) != ("both","overall","overall"):
                continue
            date = row["date"]
            if not re.fullmatch(r"[0-9]{4}-01-01", date):
                raise ValueError("Unexpected population date")
            values = result.setdefault(int(date[:4]), {})
            if row["state"] in values:
                raise ValueError("Duplicate population")
            pop = float(row["population"])*1000
            if not math.isfinite(pop) or abs(pop-round(pop)) > 1e-6:
                raise ValueError("Invalid population")
            values[row["state"]] = number(round(pop), True)
    return result


def catalogue_assets(path):
    """Follow only known dataset formats on the reviewed government host."""
    text = path.read_text(encoding="utf-8").replace(r"\/", "/")
    links = {link for link in (MOH, MY_PARQUET) if re.search(re.escape(link) + r"(?=[\x22\x27<>\s])", text)}
    if not links:
        raise ValueError("Catalogue changed")
    return sorted(links)


def malaysia(cache, year, target, check):
    failures = []

    def select(data):
        if year and year not in data:
            raise ValueError("Year not covered")
        return data

    def verified_edition(path):
        if filehash(path, check) != DIGEST:
            raise ValueError("Unreviewed Parquet revision")
        return select(projection())

    data, source = retrieve(cache, [(MOH, "health_csv", lambda p: select(malaysia_beds(p, False, check)))], failures, check)
    if not data:
        links, directory = retrieve(cache, [(MY_CATALOGUE, "my_beds_catalogue", catalogue_assets)], failures, check)
        # The reviewed file may remain available during catalogue outages.
        routes = [(MY_PARQUET, "my_beds_parquet", verified_edition),
                  (MY_API, "json", lambda p: select(malaysia_beds(p, True, check)))]
        data, source = retrieve(cache, routes, failures, check)
        if source:
            source.update(alternative=True, catalogue=directory,
                          discovered=source["url"] in (links or []))
            record("health", "recovered_alternative")
    if not data:
        raise GeoError("No matching Malaysian state beds: " + ", ".join(f["reason"] for f in failures))
    source.update(
        definition="Active public sector beds at 31 December, all types, all districts",
        representation="digest-bound reviewed projection" if source["url"] == MY_PARQUET else "parsed records",
        freshness="stale" if source["stale"] else {"hit":"cached", "download":"downloaded","revalidated":"revalidated"}.get(source["cache"],"unknown"),
        observation_year=year or max(data),
    )
    pops, denominator = retrieve(cache, [(DOSM, "health_csv", lambda p: malaysia_population(p,check))], failures, check)
    date = year or max(data)
    rows, missing = [], []
    for area, n in sorted(data[date].items()):
        pop = (pops or {}).get(date, {}).get(area)
        rate, balance = metrics(n, pop, target)
        if rate is None:
            missing.append([area,"population"])
        rows.append(dict(area=area, year=date, indicator="public_beds", value=n, unit="beds",
                         population=pop, rate=rate, balance=balance, source="Malaysia MOH", evidence=source))
    return dict(rows=rows, failures=failures, missing=missing, population_source=denominator,
                target=target, license="MOH Malaysia and DOSM, CC BY 4.0")


def cbp(path, year, check):
    if filehash(path,check) != CBP[year]:
        raise ValueError("Changed CBP edition")
    values = {name:{} for name in SECTORS.values()}
    with zipfile.ZipFile(path) as archive, archive.open(f"cbp{year%100:02d}st.txt") as stream:
        header = next(csv.reader([stream.readline().decode("ascii")]))
        column = header.index("est")
        for i, line in enumerate(stream):
            if i % 1024 == 0:
                check()
            parts = line.replace(b'"',b'').split(b',',column+1)
            sector = SECTORS.get(parts[1].decode("ascii"))
            if sector and parts[2] == b"-":
                state = parts[0].decode("ascii")
                if state in values[sector]:
                    raise ValueError("Duplicate establishment series")
                values[sector][state] = number(int(parts[column]), True)
    if any(len(v)!=51 for v in values.values()):
        raise ValueError("Missing US state")
    return values


# ISO 3166-1 alpha-3 codes, excluding regional aggregates.
ISO = set("""ABW AFG AGO AIA ALA ALB AND ARE ARG ARM ASM ATA ATF ATG AUS AUT AZE BDI BEL BEN BES BFA BGD BGR
BHR BHS BIH BLM BLR BLZ BMU BOL BRA BRB BRN BTN BVT BWA CAF CAN CCK CHE CHL CHN CIV CMR COD COG
COK COL COM CPV CRI CUB CUW CXR CYM CYP CZE DEU DJI DMA DNK DOM DZA ECU EGY ERI ESH ESP EST ETH
FIN FJI FLK FRA FRO FSM GAB GBR GEO GGY GHA GIB GIN GLP GMB GNB GNQ GRC GRD GRL GTM GUF GUM GUY
HKG HMD HND HRV HTI HUN IDN IMN IND IOT IRL IRN IRQ ISL ISR ITA JAM JEY JOR JPN KAZ KEN KGZ KHM
KIR KNA KOR KWT LAO LBN LBR LBY LCA LIE LKA LSO LTU LUX LVA MAC MAF MAR MCO MDA MDG MDV MEX MHL
MKD MLI MLT MMR MNE MNG MNP MOZ MRT MSR MTQ MUS MWI MYS MYT NAM NCL NER NFK NGA NIC NIU NLD NOR
NPL NRU NZL OMN PAK PAN PCN PER PHL PLW PNG POL PRI PRK PRT PRY PSE PYF QAT REU ROU RUS RWA SAU
SDN SEN SGP SGS SHN SJM SLB SLE SLV SMR SOM SPM SRB SSD STP SUR SVK SVN SWE SWZ SXM SYC SYR TCA
TCD TGO THA TJK TKL TKM TLS TON TTO TUN TUR TUV TWN TZA UGA UKR UMI URY USA UZB VAT VCT VEN VGB
VIR VNM VUT WLF WSM YEM ZAF ZMB ZWE""".split())


def discover_sites(cache, scope, failures, check):
    iso, level, year = scope
    if (iso,level) != ("USA",1) or year not in CBP:
        return {}
    url = f"https://www2.census.gov/programs-surveys/cbp/datasets/{year}/cbp{year%100:02d}st.zip"
    data, info = retrieve(cache, [(url,"zip",lambda p: cbp(p, year, check))], failures, check)
    return {name: dict(scope=scope, measure="count", unit="sites", publisher="US Census Bureau",
                       reference=f"County Business Patterns {year} NAICS {code} employer establishments",
                       kind="official", values=data[name], evidence=info)
            for code,name in SECTORS.items()} if data else {}


def mapped(catalog, scope, populations, discovered, partial, check):
    from .indicators import select
    items = catalog.get("indicators", [])
    if not isinstance(items,list) or len(items)>32:
        raise ValueError("Invalid indicators")
    items = list(items)
    ids = set()
    for item in items:
        if not isinstance(item,dict):
            raise ValueError("Invalid indicator")
        name = item["id"]
        if (name not in UNITS or item["domain"] != "health" or item["unit"] != UNITS[name]
                or item["measure"] != "count" or not isinstance(item["sources"],list)):
            raise ValueError("Unsupported health indicator or unit")
        ids.add(name)
    for name, candidate in discovered.items():
        if name not in ids:
            items.append(dict(id=name, domain="health", measure="count",unit="sites",sources=[]))
    merged = [dict(item, sources=([discovered[item["id"]]] if item["id"] in discovered else [])+item["sources"])
              for item in items]
    targets = catalog.get("targets",{})
    if not isinstance(targets,dict) or targets.keys()-{i["id"] for i in merged}:
        raise ValueError("Unknown target indicator")
    columns, details = select(dict(indicators=merged), scope, set(populations), partial, check)
    for name in list(columns):
        info = details[name]
        if name in discovered and info["selected"] == 0:
            info["evidence"] = discovered[name]["evidence"]
        else:
            info["classification"] = "user declared"
        target = targets.get(name)
        if name in targets:
            number(target)
        rates, balances = {}, {}
        for code, count in columns[name].items():
            check()
            rate, balance = metrics(count, populations[code], target)
            if rate is not None:
                rates[code] = rate
            if balance is not None:
                balances[code] = balance
        for suffix, values, unit in [("_rate",rates,info["unit"]+" per 10000"),
                                     ("_balance",balances,info["unit"])]:
            if suffix == "_balance" and target is None:
                continue
            columns[name+suffix] = values
            details[name+suffix] = dict(derived_from=name, unit=unit, target_per_10000=target,
                                        missing=sorted(populations.keys()-values.keys()))
    return columns, details
