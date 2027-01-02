"""One bulk query per indicator. No interpolation of missing country data."""
import csv
from datetime import date
import json
from .health_data import ISO, WHO, BANK, retrieve, series, number
from .global_check import WPP, wpp
from .stat_offices import OFFICES, INDIRECT
from .coverage_expansion import EURO, european_hospitals, METRICS, assess, region_data
from .facility_sources import STATS, bulletin
from .health_validation import egypt, medicare

# UN members plus Palestine and Holy See. Leave other ISO areas available elsewhere.
COUNTRIES = sorted(ISO-set("""ABW AIA ALA ASM ATA ATF BES BLM BMU BVT CCK COK CUW CXR CYM ESH FLK
FRO GGY GIB GLP GRL GUF GUM HKG HMD IMN IOT JEY MAC MAF MNP MSR MTQ MYT NCL NFK NIU PCN PRI PYF
REU SGS SHN SJM SPM SXM TCA TKL TWN UMI VGB VIR WLF""".split()))
OECD = ("https://sdmx.oecd.org/public/rest/v1/data/OECD.ELS.HD,"
        "DSD_HEALTH_REAC_HOSP@DF_HOSP,1.1/.H.HSPTL.._T....?format=csvfile")
UIS = "https://api.uis.unesco.org/api/public/data/indicators?indicator=GER.1&start=2020"


def parse_bulk_indicator(path, school):
    data = {}
    with path.open(encoding="utf-8-sig") as stream:
        rows = json.load(stream)["records"] if school else csv.DictReader(stream)
        for r in rows:
            if school:
                if r.get("magnitude")=="NA":
                    continue
                if r["indicatorId"]!="GER.1" or r["magnitude"]:
                    raise ValueError("Unexpected education series")
                iso, year, value = r["geoUnit"], r["year"], r["value"]
            else:
                if (r["MEASURE"]!="H" or r["UNIT_MEASURE"]!="HSPTL" or r["OWNERSHIP_TYPE"]!="_T"
                        or r["UNIT_MULT"] not in ("","0") or any(r[k]!="_Z" for k in
                        ("STATISTICAL_OPERATION","HEALTH_FUNCTION","CARE_TYPE","MEDICAL_TECH","HEALTH_CARE_PROVIDER"))):
                    raise ValueError("Unexpected hospital series")
                iso, year, value = r["REF_AREA"], r["TIME_PERIOD"], r["OBS_VALUE"]
            if iso not in COUNTRIES or value in (None,""):
                continue
            key = iso,int(year)
            if key in data:
                raise ValueError("Duplicate indicator")
            data[key] = number(value if school else int(value),not school)
    return data


def collect(cache, check, reports=False, *, history=None, include=lambda source: True):
    year = date.today().year
    results = {c:dict(iso=c,office_reference=OFFICES.get(c),alternative_reference=INDIRECT.get(c)) for c in COUNTRIES}
    audit = dict(receipts={},failures=[],references={},national={})
    indicators = METRICS
    audit["hospital_matches"] = {}
    audit["replacements"] = []

    def load(name,url,kind,parse):
        if not include(name):
            return {}
        values, receipt = retrieve(cache,[(url,kind,parse)],audit["failures"],check)
        if receipt:
            if name.startswith("SCHBSP.") and "&end=" in url:
                receipt["alternative"] = True
            audit["receipts"][name] = receipt
        return values or {}

    def put(name, source, data):
        if history is not None:
            for (country, period), value in data.items():
                if country in results and 1900 <= period <= year:
                    history.append((country, name, period, value, source))
        if name == "hospitals":
            audit["hospital_matches"][source] = sorted({c for c, y in data if c in results and 1900 <= y <= year})
        for (iso,y),v in sorted(data.items(),reverse=True):
            if iso in results and 1900 <= y <= year and y > results[iso].get(name+"_year",0):
                if name in results[iso]:
                    audit["replacements"].append(dict(iso=iso,metric=name,previous_year=results[iso][name+"_year"],
                        previous_value=results[iso][name],previous_source=results[iso][name+"_source"],new_year=y))
                results[iso].update({name:v,name+"_year":y,name+"_source":source})

    from .facility_indicators import integrate as add_indicators
    add_indicators(load,put,results)
    for name, code in zip(indicators,("SP.POP.TOTL","WHS6_102","HWF_0002","HWF_0007")):
        bank = name=="population"
        url = BANK.format(code) if bank else WHO+code
        values = load(code,url,"json",lambda p:series(p,code,COUNTRIES,0,bank,name!="beds_per_10000",check))
        put(name,code,values)
    un = load("WPP2024",WPP,"wpp",lambda p:wpp(p,None,check))
    put("un_population_2023","WPP2024",{k:v for k,v in un.items() if k[1]==2023})
    put("population","WPP2024",{k:v for k,v in un.items() if k[1]<=2023 and k[0] in results
                                 and "population" not in results[k[0]]})
    put(indicators[4],"UIS",load("UIS",UIS,"json",lambda p:parse_bulk_indicator(p,True)))
    put("hospitals","OECD",load("OECD",OECD,"hospitals",lambda p:parse_bulk_indicator(p,False)))
    put("hospitals","WHO Europe HFA_471",load("WHO Europe HFA_471",EURO,"who_euro",european_hospitals))
    audit["references"]["CAPMAS"] = load("CAPMAS",STATS,"json",bulletin)
    if include("CAPMAS"):
        egypt(cache,audit,check)
    totals = audit["national"].get("capmas_hospitals")
    if totals:
        results["EGY"]["capmas_origin"] = totals.get("origin","parsed_pdf")
        put("hospitals","CAPMAS hospitals",{("EGY",totals["year"]):totals["value"]})
    if include("CMS records"):
        medicare(cache,audit,check)
    audit["regional"] = region_data(load,audit,check)
    from .psa_facilities import collect_psa
    collect_psa(load, put, audit)
    from .singapore_schools import collect_schools
    collect_schools(load, put, audit)
    from .coverage_editions import publications
    publications(load, put, audit, check)
    if include("Jordan DOS 2025"):
        from .service_publications import jordan
        jordan(put,audit)
    from .infrastructure_data import hospital_tables
    hospital_tables(include,put,audit)
    from .hospital_sources import integrate as additional_hospitals
    additional_hospitals(include, load, put, audit)
    from .hospital_evidence import integrate as historical_hospitals
    historical_hospitals(include, load, put, audit, check)
    from .hospital_national import integrate as national_hospitals
    national_hospitals(include, put, audit, check)
    from .coverage_series import supplemental
    supplemental(load, put, audit, check)
    from .hospital_updates import modernize
    modernize(load, put, audit, check)
    historic = UIS.replace("start=2020", "start=1990&end=2019")
    put(indicators[4], "UIS archive", load("UIS archive", historic, "json", lambda p: parse_bulk_indicator(p, True)))
    if "australia_ambulance_records" in audit["national"]:
        results["AUS"]["ga_operational_ambulance_records"] = audit["national"]["australia_ambulance_records"]
    index = load("HDX","https://data.humdata.org/api/3/action/package_search?q=title%3A%22Health%20Facilities%22&rows=1000",
                 "json",lambda p:directory(p,audit))
    for iso, info in index.items():
        results[iso].update(info)
        if reports:
            url = info["osm_extract"].replace("_osm_geojson.zip","_report.html")
            results[iso]["osm_report"] = url
            results[iso].update(load("HOT "+iso,url,"hot_summary",summary))
    audit["mapped_scope"] = "© OpenStreetMap contributors, HOT, ODbL. Feature counts include non-hospitals. Absent top tags unknown."
    for row in results.values():
        assess(row,year)
        row["regional_rows"] = sum(r["iso"]==row["iso"] for r in audit["regional"])
    audit["coverage"] = {k:sum(k in r for r in results.values()) for k in indicators}
    audit["as_of"] = date.today().isoformat()
    audit["scope"] = "Availability, not accuracy. Years vary. Medicare excluded from national totals."
    audit["countries"] = list(results.values())
    return audit


def write_report(stage, report):
    from .coverage_matrix import write_matrix
    from .facility_discovery import write_discovery
    write_discovery(stage, report)
    from .service_inventory import write_services
    write_services(stage,report)
    write_matrix(stage, report)
    regions = report["national"].get("capmas_hospitals",{})
    if regions.get("governorates"):
        with (stage/"egypt_hospitals.csv").open("w",encoding="utf-8-sig",newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(["governorate","year","government","private","total","origin","CAPMAS_PDF"])
            for name, counts in regions["governorates"].items():
                writer.writerow([name,regions["year"],counts["government"],counts["private"],counts["total"],regions.get("origin","parsed_pdf"),
                                 report["receipts"]["CAPMAS hospitals"]["url"]])
    cms = report["national"].get("medicare")
    if cms:
        with (stage/"medicare.csv").open("w",encoding="utf-8-sig",newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(["state_or_territory","release","Medicare_registered_ids","CMS_CSV"])
            for state, count in sorted(cms["by_state"].items()):
                writer.writerow([state,cms["released"],count,cms["url"]])
    with (stage/"regions.csv").open("w",encoding="utf-8-sig",newline="") as stream:
        writer = csv.DictWriter(stream,["iso","area","indicator","year","value","source"])
        writer.writeheader()
        writer.writerows(report["regional"])
    rows = report["countries"]
    with (stage/"countries.csv").open("w",encoding="utf-8-sig",newline="") as stream:
        fields = ["iso"]+sorted(set().union(*(r.keys() for r in rows))-{"iso"})
        writer = csv.DictWriter(stream,fields)
        writer.writeheader()
        writer.writerows(rows)
    (stage/"coverage.json").write_text(json.dumps(report,indent=2,allow_nan=False),encoding="utf8")


def directory(path, audit=None):
    from .facility_sources import hot_url
    data = json.loads(path.read_bytes())["result"]
    if data["count"] != len(data["results"]):
        raise ValueError("Partial HDX catalogue")
    if audit is not None:
        from .coverage_matrix import candidates
        audit["hdx_candidates"] = candidates(data["results"])
    sites = {}
    for item in data["results"]:
        name = item.get("name","")
        iso = name[7:10].upper()
        if iso not in COUNTRIES or name != "hotosm_"+iso.lower()+"_health_facilities":
            continue
        if (item["organization"]["name"]=="hot" and iso.lower() in [g["name"] for g in item["groups"]]
                and any(r["url"]==hot_url(iso) and r["format"]=="GeoJSON" for r in item["resources"])):
            sites[iso] = dict(osm_extract=hot_url(iso),osm_license=item.get("license_title"),
                              osm_release=item.get("dataset_date"))
    if not sites:
        raise ValueError("No HOT resources")
    return sites


def summary(path, education_iso=None):
    import re
    if path.stat().st_size>1000000:
        raise ValueError("Oversized HOT report")
    text = path.read_text(encoding="utf8")
    if education_iso:
        if (education_iso not in COUNTRIES or
                f'/dataset/hotosm_{education_iso.lower()}_health_facilities"' not in text or
                '<h1>Education Facilities of ' not in text):
            raise ValueError("Wrong education report")
    sector = "Education" if education_iso else "Health"
    head = re.search(r'<h1>'+sector+r' Facilities of [^<]+</h1><p class="ds-meta"><b>([0-9,]+)</b> features? &middot; OpenStreetMap ([0-9-]+)',text)
    if not head:
        raise ValueError("Unknown HOT report")
    result = dict(osm_features=int(head[1].replace(",","")),osm_date=date.fromisoformat(head[2]).isoformat())
    fields = {"amenity":{"hospital","clinic","pharmacy"},"healthcare":{"laboratory"},
              "emergency":{"ambulance_station"}}
    if education_iso:
        fields = {"amenity": {"school", "university", "college", "kindergarten"}}
    for line in text.split("</tr>"):
        column = re.search(r'class="col-name">([^<]+)</span>',line)
        if column:
            for tag,count in re.findall(r'<code>([^<]+)</code> <span class="count">([0-9,]+)</span>',line):
                if tag in fields.get(column[1],()):
                    value = int(count.replace(",",""))
                    if value>result["osm_features"]:
                        raise ValueError("Impossible mapped count")
                    result["osm_"+column[1]+"_"+tag] = value
    if education_iso:
        result["osm_education_features"] = result.pop("osm_features")
        result["osm_education_date"] = result.pop("osm_date")
    return result
