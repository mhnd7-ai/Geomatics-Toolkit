"""Service identity tests with synthetic sites and immutable source evidence."""
import json
import math
from pathlib import Path
from qgis.core import QgsVectorLayer, QgsVariantUtils, QgsProcessingException
from survey_tools.geo_store import filehash
from checks import check, prepare


def site(x, token, name, category="clinic", y=.5):
    return dict(type="Feature", properties=dict(uid=token, title=name, kind=category),
                geometry=dict(type="Point", coordinates=[x, y]))


def verify_duplicates(tmp, build, run):
    def case(tag, records, **options):
        path = build("input-" + tag, records)
        stamp = filehash(path, check)
        settings = dict(MATCH_ID="uid", MATCH_NAME="title", MATCH_CATEGORY="kind")
        settings.update(options)
        out = run(tag, COUNT="", POINTS=str(path), **settings)
        report = json.loads(Path(out["JSON"]).read_bytes())
        log = tmp/tag/"duplicates.json"
        audit = json.loads(log.read_bytes())
        assert report["hashes"]["duplicates.json"] == filehash(log, check)
        assert audit["point_sha256"] == stamp == filehash(path, check)
        assert audit["input_rows"] == len(records)
        layer = QgsVectorLayer(out["GPKG"], "counts", "ogr")
        return audit, {f["region"]: f for f in layer.getFeatures()}

    exact = [site(.3, "a", "النور")] * 3
    audit, rows = case("once", exact)
    assert audit["counted_once"] == 2 and audit["review_pairs"] == 0
    assert rows[0]["service_count"] == 1 and rows[0]["svc_10k"] == 1 and rows[0]["low_cover"] == 1
    audit, rows = case("untrusted", exact, MATCH_ID="")
    assert audit["counted_once"] == 0 and rows[0]["needs_review"]
    audit, rows = case("same-building", [site(.4, "a", "النور"), site(.4, "b", "النور", "pharmacy")])
    assert not audit["review_pairs"] and rows[0]["service_count"] == 2
    close = [site(.4,"a","مَرْكَز النُّور"), site(.4001,"b","مركز النور"), site(1.4,"c","West")]
    for tag, records in (("arabic",close), ("reversed",list(reversed(close)))):
        audit, rows = case(tag, records)
        assert audit["review_pairs"] == 1 and rows[0]["needs_review"]
        assert rows[0]["pop_km2"] > 0 and rows[1]["service_count"] == 1
        assert all(QgsVariantUtils.isNull(rows[0][k]) for k in
                   ("svc_gap", "service_count", "svc_km2", "svc_capita", "svc_10k", "low_cover"))
    audit, rows = case("tight", close, MATCH_RADIUS=5)
    assert rows[0]["service_count"] == 2
    audit, rows = case("conflict", [site(.3,"x","North"), site(1.3,"x","South")])
    assert audit["review_pairs"] == 1 and all(rows[i]["needs_review"] for i in (0,1))
    audit, rows = case("unknown", [site(.3,None,None), site(.3,None,None)])
    assert rows[0]["needs_review"] and not audit["counted_once"]
    try:
        case("invalid-field", exact, MATCH_ID="atlas_fid")
    except QgsProcessingException:
        assert not (tmp/"invalid-field").exists()
    else:
        raise AssertionError("Internal FID accepted")
    from time import perf_counter
    dense = [site(.4, str(i + 1), "Clinic") for i in range(1000)]
    start = perf_counter()
    audit, rows = case("dense", dense + [dense[0]])
    assert audit["counted_once"] == 1 and audit["retained"] == 1000
    assert audit["review_pairs"] == 499500 and len(audit["review_fids"]) == 1000
    assert audit["examples_truncated"] and len(audit["examples"]) == 5000
    assert rows[0]["needs_review"] and QgsVariantUtils.isNull(rows[0]["svc_gap"])
    print("4C.4-E2 dense 1000 plus copy, seconds", perf_counter()-start, flush=True)
    mixed = [site(.4, "A", "Clinic"), site(.4, "B", "Clinic"), site(.4, "A", "Clinic")]
    mixed[-1]["properties"]["extra"] = 1
    audit, rows = case("mixed-identity", mixed + [site(1.4, "B", "West")])
    assert audit["review_pairs"] == 4 and not audit["counted_once"]
    assert len(audit["review_fids"]) == 4 and rows[1]["needs_review"]
    print("4C.4-C exact, untrusted, shared building, Arabic, order, distance, conflicts and NULL passed", flush=True)


def international(tmp, code, row, cache, opts, base):
    from survey_tools.globe_data import geom
    from worldpop_test import density
    table = tmp / (code + "-census.csv")
    table.write_text(f"code,population,year,source\n{row['id']},12345,2020,fixture\n", encoding="utf-8")
    summary, joined = density(base, tmp/(code+"-census"), WORLDPOP="", CENSUS=str(table))
    assert summary["census"]["matched"] == 1 and joined[0]["census_total"] == 12345
    assert math.isclose(joined[0]["pop_km2"] * joined[0]["area_km2"], 12345)
    print("4C.4-F census passed", code, flush=True)
    p = geom(row).pointOnSurface().asPoint()
    path = tmp/(code + "-services.geojson")
    src = tmp/(code + "-services")
    records = [site(p.x(), "S1", "Clinic", y=p.y())] * 2
    path.write_text(json.dumps(dict(type="FeatureCollection", features=records)))
    prepare(cache, check, check, [row], dict(opts, source="local", input=str(path)), src)
    data, features = density(base, tmp/(code+"-counted"), POINTS=str(src/"features/data.gpkg"),
                             METRIC=6, THRESHOLD=200, MATCH_ID="uid", MATCH_NAME="title", MATCH_CATEGORY="kind")
    assert data["duplicates"]["counted_once"] == 1 and features[0]["service_count"] == 1
    assert features[0]["svc_gap"] == max(0, math.ceil(features[0]["wp_total"]/50) - 1)
    print("4C.4-D WorldPop grid service gap passed", code, flush=True)
    assert abs(features[0]["svc_10k"] * features[0]["wp_total"] - 10000) < 1e-6
    print("4C.4-C real boundary, synthetic duplicate counted once", code, flush=True)
    limit = 10000 / features[0]["wp_total"]
    for index, factor in enumerate((1, 1.00000001, .99999999)):
        _, test = density(base, tmp/(code+"-edge"+str(index)), POINTS=str(src/"features/data.gpkg"),
                          METRIC=6, THRESHOLD=limit*factor, MATCH_ID="uid",
                          MATCH_NAME="title", MATCH_CATEGORY="kind")
        assert test[0]["svc_target"] == 1 + (index == 1), code
        assert test[0]["svc_gap"] == test[0]["low_cover"] == int(index == 1), code
    print("4C.4-E1 equality and both sides passed", code, flush=True)

    dense = [site(p.x(), str(i+1), "Site", "clinic" if i % 2 else "school", p.y())
             for i in range(120)]
    path = tmp/(code+"-dense.geojson")
    src = tmp/(code+"-dense")
    path.write_text(json.dumps(dict(type="FeatureCollection", features=dense)))
    prepare(cache, check, check, [row], dict(opts, source="local", input=str(path)), src)
    info, test = density(base, tmp/(code+"-review"), POINTS=str(src/"features/data.gpkg"),
                         METRIC=1, MATCH_ID="uid", MATCH_NAME="title", MATCH_CATEGORY="kind")
    assert info["duplicates"]["review_pairs"] == 2 * math.comb(60, 2)
    assert test[0]["needs_review"] and QgsVariantUtils.isNull(test[0]["service_count"])
    assert test[0]["pop_km2"] > 0
    print("4C.4-E2 clustered categories passed", code, flush=True)
