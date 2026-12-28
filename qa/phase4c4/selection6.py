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


def national(tmp):
    from checks import check, options, prepare, record
    from qgis.core import QgsGeometry, QgsRectangle
    from survey_tools.national import EDITIONS
    from survey_tools.population_accuracy import read_counts
    cache, opts = options(tmp)
    algo = "surveytools:national_census"
    damaged = tmp/"damaged.csv"
    damaged.write_bytes(b"<html>error</html>")
    try:
        processing.run(algo,dict(EDITION=0,LOCAL=str(damaged),OUTPUT=str(tmp/"refused")))
    except QgsProcessingException:
        assert not (tmp/"refused").exists()
    else:
        raise AssertionError("Accepted damaged file")
    for i,(iso,level,year) in enumerate(EDITIONS):
        params = dict(EDITION=i,OUTPUT=str(tmp/("national-"+iso)))
        fixture = Path(__file__).parent/"f7"/EDITIONS[(iso,level,year)][3]
        mode = "live and offline"
        try:
            out = processing.run(algo,params)
        except QgsProcessingException as exc:
            print("F7 unavailable",iso,str(exc)[:160],flush=True)
            mode = "fixture only"
            out = processing.run(algo,dict(params,LOCAL=str(fixture)))
        raw = Path(out["RAW"])
        assert raw.read_bytes() == fixture.read_bytes()
        replay = processing.run(algo,dict(EDITION=i,LOCAL=str(raw),OUTPUT=str(tmp/("offline-"+iso))))
        assert Path(out["CSV"]).read_bytes() == Path(replay["CSV"]).read_bytes()
        rows = read_counts(Path(out["CSV"]),check)[0][str(year)]
        assert len(rows) == [52,27,16][i]
        expected = [{"06":37253956,"36":19378102},{"35":44411238},{"09012":699928}][i]
        base = tmp/("areas-"+iso)
        polygons = [record(QgsGeometry.fromRect(QgsRectangle(j,0,j+1,1)), "local",iso,level,
                           "test",code,code) for j,code in enumerate(expected)]
        prepare(cache,check,check,polygons,dict(opts,source="coverage"),base)
        item = entry(tmp,base,iso,level,year)
        item.update(national=raw.relative_to(tmp).as_posix())
        report,values = run(tmp,"join-"+iso,iso,level,year,[item])
        assert values == expected and report["selected"]["table_sha256"] == EDITIONS[(iso,level,year)][2]
        print("F7",mode,"passed",iso,len(rows),values,flush=True)
