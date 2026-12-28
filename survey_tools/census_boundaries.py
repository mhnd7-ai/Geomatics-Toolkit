"""Verified same-year polygon editions for national census outputs."""
from qgis.core import QgsVectorLayer

from .geo_import import save
from .geo_store import MB, filehash, transfer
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
        "conjunto_de_datos/09mun.shp","CVEGEO")
}


def attach(stage,scope,values,local,context,check):
    if scope not in BOUNDARIES:
        raise ValueError("No verified same-year boundaries for this edition")
    url,digest,member,key = BOUNDARIES[scope]
    path = stage/"boundaries.zip"
    if local:
        if filehash(local,check)!=digest:
            raise ValueError("Wrong boundary edition")
        with local.open("rb") as source, path.open("wb") as out:
            while data := source.read(MB):
                check()
                out.write(data)
    else:
        transfer(url,path,check,lambda *_:check(),limit=96*MB,read=90)
    if filehash(path,check)!=digest:
        raise ValueError("Boundary checksum mismatch")
    uri = "/vsizip/"+path.resolve().as_posix()+"/"+member
    layer = QgsVectorLayer(uri,"boundaries","ogr")
    if not layer.isValid() or not layer.crs().isValid() or layer.fields().indexOf(key)<0:
        raise ValueError("Invalid official boundary layer")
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
    return dict(url=url,sha256=digest,key=key,year=scope[2],offline=bool(local),
                matched=len(values),output_sha256=meta["sha256"])
