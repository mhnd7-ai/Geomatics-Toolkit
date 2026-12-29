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
    for i,(iso,level,year) in enumerate(list(EDITIONS)[:3]):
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


def expanded(tmp):
    from survey_tools.national import EDITIONS
    from survey_tools.population_accuracy import read_counts
    from checks import check
    algo = "surveytools:national_census"
    from survey_tools.census_boundaries import EG_CODES
    for i in (4,3,5,6,0,1,2):
        iso,level,year = list(EDITIONS)[i]
        joined = i!=6
        dest = tmp/("expanded-"+iso+str(year))
        params = dict(EDITION=0 if i==5 else i,LATEST=i in (1,4,5,6),MIRROR=i==4,
                      BOUNDARIES=joined,OUTPUT=str(dest))
        mode = "bundled" if iso=="EGY" else "live"
        result = processing.run(algo,params)
        rows = read_counts(Path(result["CSV"]),check)[0][str(year)]
        expected = {code:r["official"] for code,r in rows.items()}
        assert len(expected)==[52,27,16,331,27,52,26][i]
        report = json.loads(Path(result["JSON"]).read_text())
        if params["LATEST"]:
            assert report["discovery"]["latest"]==year
        if iso=="EGY":
            print("F7.2 CAPMAS",report["document"]["status"],report["boundaries"]["repairs"],flush=True)
            assert report["transcribed"] and expected["EG-ALX"]==5163750
            expected = {k:expected[v] for k,v in EG_CODES.items()}
        elif iso=="GBR":
            assert expected["E06000001"]==92338 and expected["W06000024"]==58836
        elif iso=="IRL":
            assert expected["02"]==1458154
        elif i==5:
            assert expected["06"]==39538223 and report["discovery"]["requested"]==2010
        if joined:
            from multidomain81 import verify
            verify(tmp, result)
            key = report["boundaries"]["key"]
            layer = QgsVectorLayer(result["GPKG"],iso,"ogr")
            assert layer.isValid() and layer.featureCount()==len(expected)
            assert {str(f[key]):f["f6_people"] for f in layer.getFeatures()}==expected
            del layer
        replay = processing.run(algo,dict(params,EDITION=i,LATEST=False,LOCAL=result["RAW"],
                                          OUTPUT=str(tmp/("replay-"+iso+str(year))),
                                          LOCAL_ZIP=str(dest/report["boundaries"]["raw"]) if joined else ""))
        assert Path(result["CSV"]).read_bytes()==Path(replay["CSV"]).read_bytes()
        print("F7.2",iso,year,mode,len(rows),"paired" if joined else "counts", "offline OK",flush=True)
    for i in (0,3,4):
        bad = tmp/("bad-join-"+str(i))
        try:
            processing.run(algo,dict(EDITION=i,BOUNDARIES=True,OUTPUT=str(bad),
                LOCAL=str(tmp/"expanded-USA2010/states.csv"),LOCAL_ZIP=str(tmp/"expanded-BRA2022/boundaries.zip")))
        except QgsProcessingException:
            assert not bad.exists()
        else:
            raise AssertionError("Wrong vintage accepted")
    from survey_tools.census_refresh import irish
    cube = json.loads((tmp/"expanded-IRL2022/cso.json").read_bytes())
    cube["dimension"]["TLIST(A1)"]["category"]["index"].append("2032")
    cube["value"].extend(cube["value"][-81:])
    assert irish(cube)[0]==2032
    cube["value"][-1] += 1
    try:
        irish(cube)
    except ValueError:
        pass
    else:
        raise AssertionError("Invalid county subtotal accepted")
    print("F7.2 synthetic future edition and inconsistency checks passed",flush=True)


def extended(tmp):
    from survey_tools.national import EDITIONS
    from survey_tools.census_boundaries import IE_CODES
    from survey_tools.census_global import COUNTRIES
    from survey_tools.population_accuracy import read_counts
    from checks import check
    algo = "surveytools:national_census"
    for i in (6,7,8,3,2,9):
        scope = list(EDITIONS)[i]
        iso,_,year = scope
        paired = i in (6,7,8)
        dest = tmp/("f73-"+iso)
        params = dict(EDITION=i,LATEST=True,BOUNDARIES=paired,OUTPUT=str(dest))
        result = processing.run(algo,params)
        report = json.loads(Path(result["JSON"]).read_text())
        assert report["discovery"]["latest"]==year
        if paired:
            from multidomain81 import verify
            verify(tmp, result)
            layer = QgsVectorLayer(result["GPKG"],iso,"ogr")
            key = report["boundaries"]["key"]
            rows = read_counts(Path(result["CSV"]),check)[0][str(year)]
            observed = {str(f[key]):f["f6_people"] for f in layer.getFeatures()}
            assert len(observed)==[26,32,11][i-6]
            assert all(v==rows[IE_CODES.get(k,k)]["official"] for k,v in observed.items())
            del layer
            replay = processing.run(algo,dict(params,LATEST=False,LOCAL=result["RAW"],
                LOCAL_ZIP=str(dest/report["boundaries"]["raw"]),OUTPUT=str(tmp/("local73-"+iso))))
            assert Path(replay["CSV"]).read_bytes()==Path(result["CSV"]).read_bytes()
        print("F7.3",iso,year,report["regions"],report.get("boundaries",{}).get("retrieval"),flush=True)
    for i,iso in enumerate(COUNTRIES,9):
        year = COUNTRIES[iso][1]
        out = processing.run(algo,dict(EDITION=i,LOCAL=result["RAW"],OUTPUT=str(tmp/("un-"+iso))))
        rows = read_counts(Path(out["CSV"]),check)[0][str(year)]
        assert list(rows)==[iso] and rows[iso]["official"]>0
        print("F7.3 UN",iso,year,int(rows[iso]["official"]),flush=True)
    from unittest.mock import patch
    from survey_tools.geo_store import NetworkError
    with patch("survey_tools.census_recovery.transfer",side_effect=NetworkError("simulated outage")), \
            patch("survey_tools.census_refresh.transfer",side_effect=NetworkError("simulated outage")):
        recovered = processing.run(algo,dict(EDITION=7,LATEST=True,BOUNDARIES=True,OUTPUT=str(tmp/"recovered")))
        report = json.loads(Path(recovered["JSON"]).read_text())
        assert report["discovery"]["latest"] is None
        assert report["retrieval"]["mode"]==report["boundaries"]["retrieval"]["mode"]=="verified-cache"
        assert Path(recovered["CSV"]).read_bytes()==(tmp/"f73-GB-SCT/counts.csv").read_bytes()
        print("F7.3 outage recovery passed",flush=True)
