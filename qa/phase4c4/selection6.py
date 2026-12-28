"""Exercise the packaged selector with actual and controlled inputs."""
import hashlib
import json
from pathlib import Path

import processing
from qgis.core import QgsProcessingException, QgsVectorLayer

ALGO = "surveytools:select_population_source"


def entry(tmp,base,iso,level,year):
    path = base/"coverage/data.gpkg"
    return dict(iso=iso,level=level,year=year,authority="controlled QA boundary",
                areas=path.relative_to(tmp).as_posix(),areas_sha256=hashlib.sha256(path.read_bytes()).hexdigest())


def run(tmp,name,iso,level,year,entries,reviewed=True):
    if isinstance(entries,Path):
        path = entries
    else:
        path = tmp/(name+".json")
        path.write_text(json.dumps(dict(candidates=entries)))
    result = processing.run(ALGO,dict(CATALOG=str(path),ISO=iso,LEVEL=level,YEAR=year,REVIEWED=reviewed,
                                       OUTPUT=str(tmp/name)))
    report = json.loads(Path(result["JSON"]).read_text())
    layer = QgsVectorLayer(result["GPKG"],"selected","ogr")
    assert layer.isValid()
    values = {str(f[report["selected"]["key"]]):f["f6_people"] for f in layer.getFeatures()}
    del layer
    return report,values


def known(tmp,base):
    item = entry(tmp,base,"EGY",1,2017)
    try:
        run(tmp,"unreviewed","EGY",1,2017,[item],False)
    except QgsProcessingException:
        assert not (tmp/"unreviewed").exists()
    else:
        raise AssertionError("Unreviewed boundary")
    report,values = run(tmp,"census6","EGY",1,2017,[dict(item,year=2020),item])
    assert values == {"EG-ALX":5163750,"EG-C":9539673} and len(report["rejected"]) == 1
    path = Path(__file__).parent/"f55/cd.zip"
    report,values = run(tmp,"inegi6","MEX",2,2020,path,False)
    assert report["selected"]["pinned"] and len(values) == 16 and sum(values.values()) == 9209944
    assert values["09012"] == 699928
    print("F6 INEGI and CAPMAS passed",flush=True)
    table = tmp/"paired6.csv"
    table.write_text("code,year,official,worldpop,ghsl,gpw,worldpop_coverage,ghsl_coverage,gpw_coverage\n"
                     "EG-ALX,2020,100,100,103,120,1,1,1\nEG-C,2020,,500,450.5,520,.99,1,1\n")
    model = dict(item,year=2020,table=table.name,table_sha256=hashlib.sha256(table.read_bytes()).hexdigest(),
                 reference="controlled QA census")
    report,values = run(tmp,"model6","EGY",1,2020,[model])
    assert values == {"EG-ALX":103,"EG-C":450.5} and report["selected"]["source"] == "ghsl"
    print("F6 partial-count exclusion passed",flush=True)


def international(tmp,base,code,row):
    iso,level = row["iso"],int(row["level"])
    item = entry(tmp,base,iso,level,2020)
    table = tmp/("F6-"+code+".csv")
    table.write_text("code,year,official,worldpop,ghsl,gpw\n"+str(row["id"])+",2020,42,50,41,55\n")
    item.update(table=table.name,table_sha256=hashlib.sha256(table.read_bytes()).hexdigest(),
                reference="controlled QA census")
    report,values = run(tmp,"select-"+code,iso,level,2020,
                        [dict(item,iso="ZZZ"),dict(item,year=2015),dict(item,table_sha256="0"*64),item])
    assert report["selected"]["source"] == "official" and len(report["rejected"]) == 3
    assert values == {str(row["id"]):42}
    print("F6 international passed",code,flush=True)
