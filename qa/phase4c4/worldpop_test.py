"""Test the real 4B import pipeline with controlled TIFFs and live country data."""
from contextlib import contextmanager
import json
import math

import numpy as np
from osgeo import gdal, osr
from qgis.core import (QgsGeometry, QgsRectangle, QgsVectorLayer, QgsVariantUtils,
                       QgsProcessingException)
from checks import check, record, prepare, options
from survey_tools.globe_prepare import envelope
from survey_tools.geo_store import filehash


class Fixture:
    """Intercept only the download. Synthetic files never enter the actual cache."""
    def __init__(self, path, bounds, values):
        self.path = path
        w, s, e, n = bounds
        rows, cols = values.shape
        ds = gdal.GetDriverByName("GTiff").Create(str(path), cols, rows, 1, gdal.GDT_Float32)
        ref = osr.SpatialReference()
        ref.ImportFromEPSG(4326)
        ds.SetProjection(ref.ExportToWkt())
        ds.SetGeoTransform((w, (e-w)/cols, 0, n, 0, (s-n)/rows))
        band = ds.GetRasterBand(1)
        band.SetNoDataValue(-9999)
        band.WriteArray(values)
        ds.FlushCache()
        ds = None

    @contextmanager
    def fetch(self, url, kind, check, progress, *, version):
        yield self.path, dict(retrieved="synthetic", sha256=filehash(self.path, check))


def density(base, target, **params):
    import processing
    args = dict(AREAS=str(base/"coverage/data.gpkg"), WORLDPOP=str(base/"raster/data.tif"),
                METRIC=1, THRESHOLD=2, OUTPUT=str(target))
    args.update(params)
    out = processing.run("surveytools:population_services", args)
    report = json.loads((target/"map.json").read_text())
    layer = QgsVectorLayer(out["GPKG"], "fresh", "ogr")
    assert layer.isValid() and layer.loadNamedStyle(out["QML"])[1]
    return report, list(layer.getFeatures())


def verify_grid(tmp):
    cache, opts = options(tmp)
    verify_threshold(tmp, cache, opts)
    rows = [record(QgsGeometry.fromRect(QgsRectangle(a, 0, b, 1)), "local", "EGY",
                   1, "test", str(i), str(i)) for i, (a,b) in enumerate(
                       [(.25,.75), (.75,2), (2,3), (3,5)])]
    fixture = Fixture(tmp/"synthetic.tif", (0,0,5,1), np.array([[100, 20, 0, 7, -9999]]))
    base = tmp/"grid"
    prepare(fixture, check, check, rows, dict(opts, source="worldpop", year=2020), base)
    info, features = density(base, tmp/"density")
    by = {f["code"]: f for f in features}
    for i, expected in enumerate([50,45,0]):
        f = by[str(i)]
        assert f["wp_total"] == expected and f["wp_fraction"] == 1
        assert math.isclose(f["pop_km2"] * f["area_km2"], expected)
    f = by["3"]
    assert f["wp_observed"] == 7 and f["wp_fraction"] == .5 and f["needs_review"]
    assert all(QgsVariantUtils.isNull(f[k]) for k in ("wp_total","pop_km2","svc_10k"))
    assert info["worldpop"]["complete"] == 3 and info["worldpop"]["incomplete"] == 1
    coverage, _ = density(base, tmp/"coverage-map", METRIC=5)
    assert coverage["metric"] == "wp_fraction" and coverage["classification"]["minimum"] == .5
    for patch in [dict(POPULATION="population"), dict(METRIC=0)]:
        try:
            density(base, tmp/"blocked", **patch)
        except QgsProcessingException:
            assert not (tmp/"blocked").exists()
        else:
            raise AssertionError(patch)
    # A clipped area can use a fresh point count but never an inherited total.
    for name, geom, props in [
        ("area", QgsGeometry.fromRect(QgsRectangle(0,0,.75,1)), dict(svc=12)),
        ("site", QgsGeometry.fromWkt("POINT(0.4 0.5)"), dict(num=1))]:
        src = tmp/(name+".geojson")
        src.write_text(json.dumps(dict(type="FeatureCollection", features=[
            dict(type="Feature", properties=props, geometry=json.loads(geom.asJson()))])))
        prepare(cache, check, check, rows, dict(opts, source="local", input=str(src)), tmp/name)
    zones = str(tmp/"area/features/data.gpkg")
    _, data = density(base, tmp/"clipped", AREAS=zones, COUNT="svc")
    assert data[0]["wp_total"] == 50 and data[0]["needs_review"]
    assert QgsVariantUtils.isNull(data[0]["svc_10k"]) and QgsVariantUtils.isNull(data[0]["svc"])
    _, data = density(base, tmp/"sites", AREAS=zones, METRIC=0,
                      POINTS=str(tmp/"site/features/data.gpkg"))
    assert data[0]["wp_total"] == 50 and data[0]["svc_10k"] == 200
    assert not data[0]["needs_review"]
    print("4C.4-B synthetic grid: fractional edges, zero, NoData, QML passed", flush=True)


def world(tmp):
    """Run synthetic constant-density fixtures and an independent live provider pass."""
    from survey_tools.geo_catalog import NE, REGIONS, specialized
    from survey_tools.globe_data import archive, fields, geom
    from survey_tools.geo_store import GeoError

    cache, opts = options(tmp)
    cache.offline = False
    targets = {"EG-SIN", "JP-46", "DE-SN", "BR-RS", "MX-SON", "AU-WA"}
    countries = {"EGY", "JPN", "DEU", "BRA", "MEX", "AUS"}
    live = ("LUX", "RWA", "JAM", "SVN", "BEL")
    opts.update(source="worldpop", year=2020)
    collection = {}
    for level, url in enumerate((NE, REGIONS)):
        chosen = {}
        with archive(cache, url, check, check) as (layer, receipt):
            for feature in layer.getFeatures():
                v = fields(feature)
                iso = v.get("adm0_a3")
                code = v.get("iso_3166_2") if level else iso
                wanted = code in (targets if level else countries)
                if not wanted and (iso not in live or (level,iso) in collection):
                    continue
                row = record(feature.geometry(), "ne", iso, level, receipt["sha256"],
                             v["adm1_code"] if level else iso, v["name"] if level else v["admin"], url=url)
                if row["invalid"]:
                    continue
                if wanted:
                    chosen[code] = row
                else:
                    collection[level,iso] = row
            del layer
        assert set(chosen) == (targets if level else countries)
        for code, row in sorted(chosen.items()):
            bounds = envelope([row])
            # Native grid with 10 people/cell. Independent analytical reference.
            w, s, e, n = bounds
            dx, dy = (e-w)/16, (n-s)/16
            fixture = Fixture(tmp/(code+".tif"), (w-dx,s-dy,e+dx,n+dy), np.full((18,18),10))
            base = tmp/code
            prepare(fixture, check, check, [row], opts, base)
            info, features = density(base, tmp/(code+"-map"))
            expected = geom(row).area() * 10/(dx*dy)
            assert math.isclose(features[0]["wp_total"], expected, rel_tol=1e-7), code
            from duplicates import international
            international(tmp, code, row, cache, opts, base)
            import count_grids
            count_grids.international(tmp, base, code, geom(row))
            import cloud
            cloud.international(base, tmp/(code+"-cloud"), code)
            import selection6
            selection6.international(tmp,base,code,row)
        print("4C.4-B real boundaries, synthetic grid", level, sorted(chosen), flush=True)

    successes = []
    for iso in live:
        if not all((level,iso) in collection for level in (0,1)):
            continue
        url, version = specialized("worldpop", dict(iso=iso, year=2020))
        try:
            with cache.fetch(url, "tif", check, check, version=version) as (_, receipt):
                print("4C.4-B live source", iso, receipt["sha256"], flush=True)
        except (GeoError, OSError) as exc:
            print("4C.4-B external download unavailable", iso, str(exc)[:160], flush=True)
            continue
        cache.offline = True
        for level in (0,1):
            row = collection[level,iso]
            base = tmp/(iso+str(level))
            prepare(cache, check, check, [row], opts, base)
            info, features = density(base, tmp/(base.name+"-map"))
            f = features[0]
            assert f["wp_observed"] > 0 and 0 < f["wp_fraction"] <= 1
            assert info["worldpop"]["iso"] == iso and info["worldpop"]["year"] == 2020
            assert bool(f["needs_review"]) == QgsVariantUtils.isNull(f["wp_total"])
            print("4C.4-B LIVE", iso, level, row["name"], "valid fraction", f["wp_fraction"],
                  "total", f["wp_total"], "observed", f["wp_observed"], flush=True)
            if level == 1:
                verify_interior(cache, opts, tmp, row, base)
        cache.offline = False
        successes.append(iso)
        if len(successes) == 3:
            break
    print("4C.4-B live completed", successes, flush=True)
    if not successes:
        print("::warning::No fresh WorldPop downloads. Only synthetic grids verified.")


def verify_interior(cache, opts, tmp, row, base):
    """Compare an interior test window against an independent native GDAL sum."""
    from survey_tools.globe_data import geom
    from survey_tools.geo_grid import open_grid
    ds = open_grid(base/"raster/data.tif")
    band = ds.GetRasterBand(1)
    x0, dx, _, y0, _, dy = ds.GetGeoTransform()
    polygon = geom(row)
    for j in range(5, ds.RasterYSize-5, 10):
        for i in range(5, ds.RasterXSize-5, 10):
            rectangle = QgsRectangle(x0+(i-4)*dx, y0+(j+4)*dy, x0+(i+4)*dx, y0+(j-4)*dy)
            g = QgsGeometry.fromRect(rectangle)
            if not polygon.contains(g) or not band.GetMaskBand().ReadAsArray(i-5,j-5,10,10).all():
                continue
            expected = float(band.ReadAsArray(i-4,j-4,8,8).sum(dtype=np.float64))
            if expected <= 0:
                continue
            src = tmp/(base.name+"-inner.geojson")
            src.write_text(json.dumps(dict(type="FeatureCollection", features=[
                dict(type="Feature", properties=dict(idx=1), geometry=json.loads(g.asJson(17)))])))
            local = tmp/(base.name+"-inner")
            prepare(cache, check, check, [row], dict(opts, source="local", input=str(src)), local)
            _, features = density(base, tmp/(base.name+"-inner-map"), AREAS=str(local/"features/data.gpkg"))
            observed = features[0]["wp_total"]
            assert math.isclose(observed, expected, rel_tol=1e-7, abs_tol=1e-7), (observed, expected)
            print("4C.4-B verified 64 real cells", row["iso"], row["name"], expected, observed, flush=True)
            return
    raise AssertionError("No fully observed interior test window")

def verify_threshold(tmp, cache, opts):
    from fractions import Fraction
    from survey_tools.population_services import service_requirement
    m = Fraction(1, 10000)
    assert math.ceil(service_requirement(30000.000000000004, m, False)) == 4
    assert math.ceil(service_requirement(30000.000000001, m, True)) == 4
    assert math.ceil(service_requirement(1e-16, m, True)) == 1
    assert math.ceil(service_requirement("10000000000000.01", m, True)) == 1000000001
    probe = [record(QgsGeometry.fromRect(QgsRectangle(.1, 0, .4, 1)), "local", "EGY",
                    1, "trial", "1", "trial")]
    grid = Fixture(tmp/"edge.tif", (0, 0, 1, 1), np.array([[100000]]))
    prepare(grid, check, check, probe, dict(opts, source="worldpop", year=2020), tmp/"edge-grid")
    src = tmp/"edge.geojson"
    points = [dict(type="Feature", properties=dict(num=i),
                   geometry=dict(type="Point", coordinates=[.15+i*.1, .5])) for i in range(3)]
    src.write_text(json.dumps(dict(type="FeatureCollection", features=points)))
    prepare(cache, check, check, probe, dict(opts, source="local", input=str(src)), tmp/"edge-sites")
    for i, t in enumerate((1, .9999999999, 1.0000000001)):
        data, rows = density(tmp/"edge-grid", tmp/("edge-map"+str(i)), METRIC=6, THRESHOLD=t,
                             POINTS=str(tmp/"edge-sites/features/data.gpkg"))
        f = rows[0]
        assert abs(f["wp_total"] - 30000) < 1e-8 and f["service_count"] == 3
        assert f["svc_target"] == 3 + (i == 2)
        assert f["low_cover"] == f["svc_gap"] == data["coverage"]["low"] == int(i == 2)
        if i == 0:
            assert f["svc_10k"] == 1 and f["svc_capita"] == .0001
    print("4C.4-E1 fractional cell, strict field, cap and real gaps passed", flush=True)
