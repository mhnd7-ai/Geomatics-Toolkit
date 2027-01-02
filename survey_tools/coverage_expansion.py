"""F8.2.5: scoped official sources. Never turn a sector or a rate into a national count."""
import json
import re
from datetime import date

from .health_validation import run_tool
from .health_data import number, MOH, malaysia_beds

EURO = "https://gateway.euro.who.int/en/indicators/hfa_471-5011-number-of-hospitals/"
INDIA = "https://nhm.tn.gov.in/wp-content/uploads/2026/Key_Statistics/RBI/RBI%20Statistics%20Handbook%202023-24.pdf"
BRAZIL = ("https://servicodados.ibge.gov.br/api/v3/agregados/6579/periodos/-1/"
          "variaveis/9324?localidades=N3%5Ball%5D")
METRICS = ("population","beds_per_10000","doctors","nurses_midwives","primary_ger_pct","hospitals")


def european_hospitals(path):
    from html.parser import HTMLParser

    class Script(HTMLParser):
        active = False
        def handle_starttag(self, tag, attrs):
            self.active = tag=="script" and dict(attrs).get("class")=="js-ssr-visualization"

        def handle_endtag(self, tag):
            self.active = False

        def handle_data(self, text):
            if not self.active:
                return
            payload = json.loads(json.loads(text)["data"])
            if payload["MEASURE"]["id"]!="HFA_471":
                return
            for series in payload["series"]:
                if series["id"]!="ALL":
                    continue
                for group in series["categories"]:
                    iso = group["category"]
                    if not re.fullmatch("[A-Z]{3}",iso):
                        continue
                    for item in group["subcategories"]:
                        if item["value"] is None:
                            continue
                        if not re.fullmatch("Y[12][0-9]{3}",item["subcategory"]):
                            raise ValueError("Invalid period")
                        key = iso,int(item["subcategory"][1:])
                        count = number(item["value"],True)
                        if result.get(key,count)!=count:
                            raise ValueError("Inconsistent WHO observations")
                        result[key] = count

    result = {}
    parser = Script()
    parser.feed(path.read_text(encoding="utf-8-sig"))
    parser.close()
    if not result:
        raise ValueError("No WHO Europe hospital series")
    return result


def brazil(path):
    obj, = json.loads(path.read_bytes())
    group, = obj["resultados"]
    if obj["id"]!="9324" or obj["unidade"]!="Pessoas" or group["classificacoes"]:
        raise ValueError("Not IBGE state estimates")
    data, codes = {},set()
    for row in group["series"]:
        loc = row["localidade"]
        if loc["nivel"]["id"]!="N3" or loc["id"] in codes:
            raise ValueError("Invalid IBGE state")
        codes.add(loc["id"])
        (year,value), = row["serie"].items()
        data.setdefault(int(year),{})[loc["nome"]] = number(int(value),True)
    if len(codes)!=27 or len(data)!=1 or len(next(iter(data.values())))!=27:
        raise ValueError("Incomplete Brazil")
    return data


def indian_public(text):
    if "STATE-WISE NUMBER OF GOVERNMENT HOSPITALS" not in text or "31.12.2022" not in text:
        raise ValueError("Unexpected Indian bulletin")
    result = {}
    for line in text.splitlines():
        parts = line.rsplit(None,6)
        if len(parts)!=7 or not all(re.fullmatch(r"[0-9][0-9,]*|\.",s) for s in parts[1:]):
            continue
        name = parts[0].strip()
        rural,urban,total = [int(s.replace(",","")) if s!="." else 0 for s in parts[1:4]]
        if rural+urban!=total or name in result or parts[3]==".":
            raise ValueError("Inconsistent public hospitals")
        result[name] = total
    published = result.pop("ALL INDIA")
    if len(result)!=36:
        raise ValueError("Incomplete Indian table")
    return dict(published=published,regions=result)


def region_data(load, audit, check):
    rows = []
    def add(iso, source, metric, year, values):
        for area, v in sorted(values.items()):
            rows.append(dict(iso=iso,area=area,indicator=metric,year=year,value=v,source=source))
    cap = audit["national"].get("capmas_hospitals",{})
    if cap.get("governorates"):
        add("EGY","CAPMAS hospitals","hospitals",cap["year"],{k:v["total"] for k,v in cap["governorates"].items()})
    cms = audit["national"].get("medicare")
    if cms:
        add("USA","CMS records","medicare_ids_release_year",int(cms["released"][:4]),cms["by_state"])
    for iso, source, metric, url, kind, parse in [
        ("BRA","IBGE 6579","population_estimate",BRAZIL,"json",brazil),
        ("MYS","MY MOH","public_beds",MOH,"health_csv",lambda p:malaysia_beds(p,False,check)),
        ("IND","RBI Table 24","government_hospitals",INDIA,"india_pdf",
         lambda p:indian_public(run_tool("pdftotext","-f","75","-l","75","-layout",str(p),"-")))]:
        data = load(source,url,kind,parse)
        if iso=="IND" and data:
            delta = sum(data["regions"].values())-data["published"]
            audit["india_check"] = dict(state_sum_minus_published=delta,reported=data["published"],
                                         matching_rows=[k for k,v in data["regions"].items() if v==delta],
                                         excluded_from_national=True)
            if delta:
                metric += "_unreconciled"
            data = {2022:data["regions"]}
        years = [y for y in data if 1900<=y<=date.today().year]
        if years:
            y = max(years)
            add(iso,source,metric,y,data[y])
    stations = load("Geoscience Australia",AUSTRALIA,"json",ambulance)
    if stations:
        add("AUS","Geoscience Australia","operational_ambulance_station_records",None,stations)
        audit["national"]["australia_ambulance_records"] = sum(stations.values())
    return rows


def assess(row, year):
    """Age bands for triage only. Missing observations never earn points."""
    ages = {m:year-row[m+"_year"] for m in METRICS if m in row}
    row["available_of_6"] = len(ages)
    row["missing"] = "|".join(m for m in METRICS if m not in ages)
    row["older_than_5y"] = "|".join(k for k,v in ages.items() if v>5)
    row["recent_of_6"] = sum(0<=a<=5 for a in ages.values())
    row["coverage_pct"] = round(100*len(ages)/len(METRICS),2)
    row["freshness_pct"] = round(100*row["recent_of_6"]/len(ages),2) if ages else None
    row["oldest_year"] = year-max(ages.values()) if ages else None
    row["documented_of_6"] = sum(bool(row.get(k+"_source")) for k in ages)


AUSTRALIA = ("https://services.ga.gov.au/gis/rest/services/Emergency_Management_Facilities/MapServer/0/query?"
             "where=1%3D1&outFields=objectid%2Cfacility_state%2Cfacility_operationalstatus%2Cfacility_date"
             "&returnGeometry=false&f=json")


def ambulance(path):
    from collections import Counter
    obj = json.loads(path.read_bytes())
    if obj.get("exceededTransferLimit"):
        raise ValueError("Partial ambulance register")
    ids, states = set(), Counter()
    for feature in obj["features"]:
        row = feature["attributes"]
        uid = row["objectid"]
        if not isinstance(uid,int) or uid in ids or not row["facility_state"]:
            raise ValueError("Invalid station")
        ids.add(uid)
        if row["facility_operationalstatus"]=="OPERATIONAL":
            states[row["facility_state"]] += 1
    if len(states)!=8:
        raise ValueError("Expected eight Australian jurisdictions")
    return dict(states)
