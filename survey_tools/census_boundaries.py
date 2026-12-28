"""Verified same-year polygon editions for national census outputs."""
from qgis.core import QgsVectorLayer, QgsFeatureRequest, edit

from .geo_import import save
from .geo_store import MB, filehash
from .census_recovery import verified
from .source_algorithm import joined

BOUNDARIES = {
    ("USA",1,2010): (
        "https://www2.census.gov/geo/tiger/GENZ2010/gz_2010_us_040_00_500k.zip",
        "d3f58eabf618304f9a86a8b4435edff9eca86aa2ad88542fdc7b6ce2f8bf0bf9",
        "gz_2010_us_040_00_500k.shp","STATE"),
    ("BRA",1,2022): (
        "https://geoftp.ibge.gov.br/organizacao_do_territorio/malhas_territoriais/"
        "malhas_municipais/municipio_2022/Brasil/BR/BR_UF_2022.zip",
        "282ec7f0f0beeeead45e6609f4ffffce161bda04cb8ee0afcad2316d1c841bcb",
        "BR_UF_2022.shp","CD_UF"),
    ("MEX",2,2020): (
        "https://www.inegi.org.mx/contenidos/productos/prod_serv/contenidos/espanol/"
        "bvinegi/productos/geografia/marcogeo/889463807469/09_ciudaddemexico.zip",
        "685b912f5458138a70726cff41aff828473e14264c43289d3b21f86a9df00320",
        "conjunto_de_datos/09mun.shp","CVEGEO"),
    ("GBR",2,2021): (
        "https://services1.arcgis.com/ESMARspQHYMw9BZ9/arcgis/rest/services/"
        "Local_Authority_Districts_December_2021_UK_BGC_2022/FeatureServer/0/query?"
        "where=1%3D1&outFields=LAD21CD%2CLAD21NM&outSR=4326&f=geojson",
        "93a1700fe26ef81f8efec78f14d084bd4da36943f78ee68e2b6cd804d30d77b9",None,"LAD21CD"),
    ("EGY",1,2017): (
        "https://services5.arcgis.com/OesGQ9lCC4iHd7Hh/arcgis/rest/services/egy_prv/"
        "FeatureServer/0/query?where=1%3D1&outFields=*&outSR=4326&f=geojson",
        "a5e8cbf320fc1c84b941a00a5a95c040056a15719cbb9862013c21f712d8f5a5",None,"ADM1_PCODE"),
    ("USA",1,2020): (
        "https://www2.census.gov/geo/tiger/GENZ2020/shp/cb_2020_us_state_500k.zip",
        "dcc877984a3e4d59c1ee8d068b6681517c545e0c1827b7e78a7c2c7cbb167da6",
        "cb_2020_us_state_500k.shp","STATEFP")
}


BOUNDARIES["GB-NIR",2,2021] = BOUNDARIES["GBR",2,2021]
BOUNDARIES["GB-SCT",2,2022] = (
    "https://services1.arcgis.com/ESMARspQHYMw9BZ9/arcgis/rest/services/"
    "Local_Authority_Districts_December_2022_UK_BGC_V2/FeatureServer/0/query?"
    "where=LAD22CD%20LIKE%20%27S%25%27&outFields=LAD22CD%2CLAD22NM&outSR=4326&f=geojson",
    "329d26643e630fd6ea9c8312c134e68e492d5a11a96ada9fdccd94aa82c6b2ff",None,"LAD22CD")
BOUNDARIES["IRL",1,2022] = (
    "https://services-eu1.arcgis.com/BuS9rtTsYEV5C0xh/arcgis/rest/services/"
    "ICWGPII2022_GPIIA05_CO/FeatureServer/0/query?where=1%3D1&outFields=County%2CYear&outSR=4326&f=geojson",
    "015b41bc0befd4de40c9bdbde3ee53d234da74ef69497b07c6983d248d5b56ef",None,"County")
IE_CODES = {"Co. "+name:f"{i:02}" for i,name in enumerate((
    "Carlow Dublin Kildare Kilkenny Laois Longford Louth Meath Offaly Westmeath Wexford Wicklow "
    "Clare Cork Kerry Limerick Tipperary Waterford Galway Leitrim Mayo Roscommon Sligo Cavan Donegal Monaghan"
).split(),1)}

EG_CODES = dict(zip(
    "EG01 EG02 EG03 EG04 EG11 EG12 EG13 EG14 EG15 EG16 EG17 EG18 EG19 EG21 EG22 EG23 EG24 EG25 EG26 EG27 EG28 EG29 EG31 EG32 EG33 EG34 EG35".split(),
    ("EG-"+code for code in "C ALX PTS SUZ DT DK SHR KB KFS GH MNF BH IS GZ BNS FYM MN AST SHG KN ASN LX BA WAD MT SIN JS".split())))


def attach(stage,scope,values,local,context,check):
    if scope not in BOUNDARIES:
        raise ValueError("No verified same-year boundaries for this edition")
    url,digest,member,key = BOUNDARIES[scope]
    path = stage/("boundaries.zip" if member else "boundaries.geojson")
    retrieval = dict(mode="local")
    if local:
        if filehash(local,check)!=digest:
            raise ValueError("Wrong boundary edition")
        with local.open("rb") as source, path.open("wb") as out:
            while data := source.read(MB):
                check()
                out.write(data)
    else:
        retrieval = verified(url,path,digest,check,96*MB)
    if filehash(path,check)!=digest:
        raise ValueError("Boundary checksum mismatch")
    uri = "/vsizip/"+path.resolve().as_posix()+"/"+member if member else str(path)
    layer = QgsVectorLayer(uri,"boundaries","ogr")
    if not layer.isValid() or not layer.crs().isValid() or layer.fields().indexOf(key)<0:
        raise ValueError("Invalid official boundary layer")
    if scope[0]=="EGY" and layer.fields().indexOf("validOn")<0:
        raise ValueError("Missing validity date")
    repairs = {}
    if scope[0]=="GB-NIR":
        layer = layer.materialize(QgsFeatureRequest().setFilterExpression("left(LAD21CD,1)='N'"))
    if scope[0]=="IRL":
        if any(str(f["Year"])!="2022" for f in layer.getFeatures()):
            raise ValueError("Incorrect Irish county vintage")
        values = {name:values[code] for name,code in IE_CODES.items()}
    if scope[0]=="GBR":
        layer = layer.materialize(QgsFeatureRequest().setFilterExpression("left(LAD21CD,1) IN ('E','W')"))
    if scope==("USA",1,2020):
        layer = layer.materialize(QgsFeatureRequest().setFilterExpression("STATEFP NOT IN ('60','66','69','78')"))
    if scope[0]=="EGY":
        layer = layer.materialize(QgsFeatureRequest())
        with edit(layer):
            for f in layer.getFeatures():
                check()
                code = str(f[key])
                if int(f["validOn"])!=1492732800000:
                    raise ValueError("Unexpected validity date")
                g = f.geometry()
                if code=="EG11" and not g.isGeosValid():
                    fixed = g.makeValid()
                    delta = abs(fixed.area()-g.area())/g.area()
                    if delta>1e-10 or not fixed.isGeosValid() or not layer.changeGeometry(f.id(),fixed):
                        raise ValueError("Damietta repair exceeds tolerance")
                    repairs[code] = dict(method="makeValid",relative_area_change=delta)
        values = {code:values[iso] for code,iso in EG_CODES.items()}
    codes = set()
    for f in layer.getFeatures():
        check()
        code = str(f[key])
        if code in codes or f.geometry().isEmpty() or not f.geometry().isGeosValid():
            raise ValueError("Duplicate code or invalid polygon")
        codes.add(code)
    if codes!=values.keys():
        raise ValueError("Census and boundary codes do not match")
    result = joined(layer,key,values,check)
    meta = {}
    stats = save(result,stage,{},meta,context,check)
    if stats["written"]!=len(values) or stats["invalid"] or stats["empty"]:
        raise ValueError("Incomplete boundary export")
    return dict(url=url,retrieval=retrieval,sha256=digest,key=key,year=scope[2],offline=bool(local),
                raw=path.name,repairs=repairs,third_party_mirror=scope[0]=="EGY",
                matched=len(values),output_sha256=meta["sha256"])
