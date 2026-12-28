"""Rebuild the INEGI 2020 comparison from the official ZIP and native rasters."""
import csv
from pathlib import Path
from osgeo import gdal, ogr, osr
from qgis.core import QgsGeometry
from survey_tools.worldpop_zones import PopulationGrid


GAUL = dict(zip(("Alvaro Obregon|Azcapotzalco|Benito Juarez|Coyoacan|Cuajimalpa De Morelos|"
                 "Cuauhtemoc|Gustavo A. Madero|Iztacalco|Iztapalapa|La Magdalena Contreras|"
                 "Miguel Hidalgo|Milpa Alta|Tlahuac|Tlalpan|Venustiano Carranza|Xochimilco").split("|"),
                [10,2,14,3,4,15,5,6,7,8,16,9,11,12,17,13]))


def measure(root, reference, output, old=False, models=("wp","gh","gp")):
    with reference.open() as stream:
        totals = {r["code"]:int(r["official"]) for r in csv.DictReader(stream)}
    assert len(totals) == 16 and sum(totals.values()) == 9209944
    source = ogr.Open(str(root/"gaul.geojson") if old else "/vsizip/"+str(root.resolve()/"cd.zip")+"/conjunto_de_datos/09mun.shp")
    layer = source.GetLayer()
    rows = {}
    for key in models:
        grid = PopulationGrid.__new__(PopulationGrid)
        grid.dataset = gdal.Open(str(root/(key+".tif")))
        grid.info = dict(complete=0,incomplete=0)
        grid.transform = None
        target = grid.dataset.GetSpatialRef()
        target.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
        source_crs = layer.GetSpatialRef()
        if not old and key in ("wp","gp"):
            # Pin the operation actually used by PROJ for this INEGI .prj on Debian 13.
            assert source_crs.GetAttrValue("PROJECTION").startswith("Lambert_Conformal_Conic")
            options = osr.CoordinateTransformationOptions()
            options.SetOperation(
                "+proj=pipeline +step +inv +proj=lcc +lat_0=12 +lon_0=-102 +lat_1=17.5 +lat_2=29.5 "
                "+x_0=2500000 +y_0=0 +ellps=GRS80 +step +proj=cart +ellps=GRS80 "
                "+step +proj=helmert +x=0.99343 +y=-1.90331 +z=-0.52655 +rx=0.02591467 "
                "+ry=0.00942645 +rz=0.01159935 +s=0.00171504 +dx=0.00079 +dy=-0.0006 "
                "+dz=-0.00134 +drx=6.667e-05 +dry=-0.00075744 +drz=-5.133e-05 +ds=-0.00010201 "
                "+t_epoch=1997 +convention=coordinate_frame +step +inv +proj=cart +ellps=GRS80 "
                "+step +proj=unitconvert +xy_in=rad +xy_out=deg +step +proj=axisswap +order=2,1")
            op = osr.CreateCoordinateTransformation(source_crs,target,options)
            x,y,_ = op.TransformPoint(2800000,800000)
            assert abs(x+99.14028470247)<1e-8 and abs(y-19.16945465199)<1e-8, (x,y)
        else:
            op = osr.CoordinateTransformation(source_crs,target)
        layer.ResetReading()
        seen = set()
        for feature in layer:
            code = f'09{GAUL[feature["ADM2_NAME"]]:03d}' if old else feature["CVEGEO"]
            assert code in totals and code not in seen
            seen.add(code)
            geom = feature.GetGeometryRef().Clone()
            assert geom.Transform(op) == 0
            polygon = QgsGeometry()
            polygon.fromWkb(bytes(geom.ExportToWkb()))
            full, count, fraction = grid.estimate(polygon,lambda:None)
            assert count is not None and (full is not None or fraction < 1)
            rows.setdefault(code,[]).append((count,1 if full is not None else fraction))
        assert seen == set(totals)
    with output.open("x",newline="") as stream:
        writer = csv.writer(stream,lineterminator="\n")
        names = [dict(wp="worldpop",gh="ghsl",gp="gpw")[key] for key in models]
        writer.writerow(["code","year","official",*names]+[s+"_coverage" for s in names])
        for code in sorted(rows):
            counts, coverage = zip(*rows[code])
            writer.writerow([code,2020,totals[code],*counts,*coverage])


if __name__ == "__main__":
    import sys
    root, reference, out = map(Path,sys.argv[1:])
    measure(root,reference,out/"gaul.csv",True)
    measure(root,reference,out/"inegi.csv")


def verify55(tmp, folder):
    import json
    import processing
    from qgis.core import QgsGeometry, QgsRectangle
    import numpy as np

    result = processing.run("surveytools:population_accuracy",dict(
        TABLE=str(folder/"inegi.csv"),BASELINE=str(folder/"gaul.csv"),OUTPUT=str(tmp/"review55")))
    year = json.loads(Path(result["JSON"]).read_text())["years"]["2020"]
    review = year["boundary_review"]
    assert len(year["common_codes"]) == 6
    assert review["common_codes"] == ["09008","09009","09012","09014"]
    for model,n,pct in (("worldpop",4,6.24429),("ghsl",16,14.07407),("gpw",16,4.81450)):
        values = review["by_source"][model]
        assert values["after"]["n"] == n and abs(values["after"]["mape_pct"]-pct)<.00001
        assert values["before"]["mape_pct"] > pct
    fixtures = Path(__file__).parent/"f55"
    sample = tmp/"official-gpw.csv"
    measure(fixtures,folder/"inegi.csv",sample,models=("gp",))
    def keyed(path):
        with path.open() as stream:
            return {r["code"]:float(r["gpw"]) for r in csv.DictReader(stream)}
    expected, actual = keyed(folder/"inegi.csv"),keyed(sample)
    assert expected.keys() == actual.keys()
    maximum = max(abs(expected[k]-actual[k]) for k in expected)
    assert maximum < 1, maximum
    grid = PopulationGrid.__new__(PopulationGrid)
    grid.dataset = gdal.GetDriverByName("MEM").Create("",4,2,1,gdal.GDT_Float32)
    grid.dataset.SetProjection("ESRI:54009")
    grid.dataset.SetGeoTransform((0,100,0,200,0,-100))
    grid.dataset.GetRasterBand(1).WriteArray(np.full((2,4),3.0))
    grid.transform = None
    grid.info = dict(complete=0,incomplete=0)
    assert grid.estimate(QgsGeometry.fromRect(QgsRectangle(50,0,350,200)),lambda:None)[0] == 18
    print("F5.5 INEGI 16 and paired review passed",flush=True)
    for new,old,n in [("countries","countries2020",2),("mexico","matched2020",5)]:
        params = dict(TABLE=str(folder.parent/"phase4c4f53"/(new+".csv")),
                      BASELINE=str(folder.parent/"phase4c4f5"/(old+".csv")),
                      OUTPUT=str(tmp/("review55-"+new)))
        run = processing.run("surveytools:population_accuracy",params)
        review = json.loads(Path(run["JSON"]).read_text())["years"]["2020"]["boundary_review"]
        assert not review["common_codes"] and len(review["by_source"]["gpw"]["codes"]) == n
        print("F5.5 coverage review passed",new,n,flush=True)
