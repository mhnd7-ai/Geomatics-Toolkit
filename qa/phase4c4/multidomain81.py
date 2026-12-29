"""Real census polygons with explicitly synthetic sector values."""
import json
from pathlib import Path
import processing
from qgis.core import QgsVectorLayer, QgsProcessingException, QgsVariantUtils


def verify(tmp, result):
    source = json.loads(Path(result["JSON"]).read_text())
    scope = source["scope"]
    key = source["boundaries"]["key"]
    layer = QgsVectorLayer(result["GPKG"], "base", "ogr")
    people = {str(f[key]): f["f6_people"] for f in layer.getFeatures()}
    codes = sorted(people)
    del layer
    tag = scope[0] + str(scope[2])
    catalog = tmp / (tag + ".json")
    def indicator(domain, name, values):
        row = dict(scope=scope, measure="count", unit="sites", publisher="QA", reference="fixture",
                   kind="synthetic", values=values)
        wrong = dict(row, scope=[*scope[:2], scope[2]-1])
        return dict(id=name, domain=domain, unit="sites", measure="count", sources=[wrong,row])

    items = [indicator("health","clinics",dict(zip(codes,range(len(codes))))),
             indicator("education","schools",{code:3 for code in codes[1:]})]
    catalog.write_text(json.dumps(dict(indicators=items)))
    params = dict(SOURCE=result["JSON"], CATALOG=str(catalog), OUTPUT=str(tmp/("multi-"+tag)))
    algo = "surveytools:multidomain_indicators"
    try:
        processing.run(algo,params)
    except QgsProcessingException as exc:
        assert "Insufficient coverage" in str(exc), str(exc)
        assert not Path(params["OUTPUT"]).exists()
    else:
        raise AssertionError("Unapproved partial coverage")
    out = processing.run(algo,dict(params,PARTIAL=True))
    audit = json.loads(Path(out["JSON"]).read_text())
    assert audit["indicators"]["schools"]["missing"]==codes[:1]
    assert audit["indicators"]["clinics"]["selected"]==1
    layer = QgsVectorLayer(out["GPKG"],"domains","ogr")
    rows = {str(f[key]):f for f in layer.getFeatures()}
    assert rows.keys()==people.keys()
    for i,code in enumerate(codes):
        assert rows[code]["f6_people"]==people[code] and rows[code]["f8_clinics"]==i
        assert (rows[code]["f8_schools"]==3 if i else QgsVariantUtils.isNull(rows[code]["f8_schools"]))
    from health82 import regional
    regional(tmp,result,scope,people,key,items[0])
    print("F8.1",tag,len(codes),"real census + synthetic health and education OK",flush=True)
