"""Published census snapshots and independent checks of their coverage."""
import json
import re
import zipfile

DYB = "https://unstats.un.org/unsd/demographic-social/products/dyb/documents/DYB2025/table03.xls"
CALENDAR = "https://unstats.un.org/unsd/demographic-social/census/censusdates/"
NOMIS = "https://www.nomisweb.co.uk/api/v01/dataset/def.sdmx.json"
NRS = "https://www.scotlandscensus.gov.uk/sitemap.xml"
COUNTRIES = {
    "SAU":("Saudi Arabia",2022), "ARE":("United Arab Emirates",2005),
    "JOR":("Jordan",2015), "MAR":("Morocco",2024), "IND":("India",2011),
    "CHN":("China",2020), "JPN":("Japan",2020), "AUS":("Australia",2021),
    "CAN":("Canada",2021), "DEU":("Germany",2022), "FRA":("France",2021)
}
EXTRA = {
    ("GB-SCT",2,2022): ("NRS Scotland (rounded)",
        "https://www.scotlandscensus.gov.uk/media/h5qokkij/scotland-s-census-2022-first-results-rounded-population-estimates-data.xlsx",
        "40dd2b48e67c0cd736ec776c7fc8d8fa231e4b9f39413dec110f9d4ec9b6561f","scotland.xlsx"),
    ("GB-NIR",2,2021): ("NISRA Northern Ireland",
        "https://www.nisra.gov.uk/system/files/statistics/census-2021-ms-a01.xlsx",
        "75256392409cb30e7b7dc0a2929e17bc1174edf5b7ee97829d2b72079aeeb2bf","ni.xlsx")
}
for iso,(name,year) in COUNTRIES.items():
    EXTRA[iso,0,year] = (name+" (UN DYB 2025)",DYB,
        "cd1e89b017650932cc80c98e15310b0ffd04ac879c8a28bc195ff1f6c898445d","table03.xls")


def extract(path,scope):
    """Run only on digest-verified editions. Never take the mid-year columns."""
    iso,_,year = scope
    if iso in COUNTRIES:
        rows = re.findall(r"<ss:Row\b[^>]*>(.*?)</ss:Row>",path.read_text("utf-8-sig"),re.S)
        for i,row in enumerate(rows):
            cells = re.findall(r"<ss:Data[^>]*>(.*?)</ss:Data>",row,re.S)
            if cells and cells[0].split(" - ")[0]==COUNTRIES[iso][0]:
                date,kind,n = re.findall(r"<ss:Data[^>]*>(.*?)</ss:Data>",rows[i+1],re.S)[:3]
                if date.endswith(" "+str(year)) and kind in ("DJ","DF") and n.isdecimal() and int(n)>0:
                    return {iso:int(n)}
        raise ValueError("Census field missing")
    sc = iso=="GB-SCT"
    sheet,start,col,count,total = (4,6,"D",32,5436600) if sc else (7,7,"C",11,1903175)
    with zipfile.ZipFile(path) as book:
        strings = re.findall(r"<si>(.*?)</si>",book.read("xl/sharedStrings.xml").decode(),re.S)
        text = book.read(f"xl/worksheets/sheet{sheet}.xml").decode()
    cells = dict(re.findall(r'<c r="([BCD][0-9]+)"[^>]*><v>([0-9]+)</v>',text))
    values = {}
    for i in range(start,start+count):
        code = re.sub("<[^>]*>","",strings[int(cells[f"B{i}"])])
        if not re.fullmatch(("S12" if sc else "N09")+"[0-9]{6}",code):
            raise ValueError("Invalid district code")
        values[code] = int(cells[col+str(i)])
    if len(values)!=count or sum(values.values())!=total:
        raise ValueError("District control total failed")
    return values


def catalogue_year(iso,path):
    if iso=="GBR":
        series = json.loads(path.read_bytes())["structure"]["keyfamilies"]["keyfamily"]
        return max(int(m[1]) for item in series if item["name"]["value"].startswith("TS001 -")
                   and (m:=re.fullmatch(r"NM_(20[0-9]{2})_1",item["id"])))
    text = path.read_text("utf-8-sig")
    if iso=="GB-SCT":
        return max(map(int,re.findall(r"/documents/scotlands-census-(\d{4})-rounded-population-estimates-data/",text)))
    name = {"MEX":"Mexico","GB-NIR":"- Northern Ireland"}.get(iso,COUNTRIES.get(iso,("",))[0])
    for row in text.split('<div class="row">'):
        fields = [re.sub("<[^>]*>","",v).strip() for v in
                  re.findall(r'<div class="col-md-2"[^>]*>(.*?)</div>',row,re.S)]
        if fields and fields[0].split(" (")[0]==name:
            return max(int(y) for v in fields[1:] if not v.startswith("(")
                       for y in re.findall(r"\b(?:19|20)\d\d\b",v))
    raise ValueError("No census calendar match")
