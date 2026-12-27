"""Read fresh public-domain Natural Earth data, then run the packaged renderer offline."""
from survey_tools.globe_data import archive, fields, record
from survey_tools.geo_catalog import REGIONS, NE
from survey_tools.globe_prepare import prepare
from survey_tools.geo_catalog import PLACES
from checks import check, options
from survey_tools.thematic_render import render
from qgis.PyQt.QtGui import QImage, QColor


def world(tmp):
    cache, opts = options(tmp)
    cache.offline = False
    wanted = {"EGY", "JPN", "AUS", "DEU", "BRA", "MEX"}
    with archive(cache, PLACES, check, check) as (places, _):
        assert places.featureCount() > 0
        del places
    for level, url in enumerate((NE, REGIONS)):
        chosen = {}
        with archive(cache, url, check, check) as (layer, receipt):
            for feature in layer.getFeatures():
                v = fields(feature)
                iso = v.get("adm0_a3")
                if iso not in wanted or iso in chosen:
                    continue
                code = v.get("adm1_code") if level else iso
                name = v.get("name") if level else v.get("admin")
                if code and name:
                    row = record(feature.geometry(), "ne", iso, level, receipt["sha256"],
                                 code, name, url=url)
                    if not row["invalid"]:
                        chosen[iso] = row
                if len(chosen) == len(wanted):
                    break
            del layer
        assert set(chosen) == wanted, chosen.keys()
        cache.offline = True
        regions = list(chosen.values())
        base = tmp / ("admin" + str(level))
        prepare(cache, check, check, regions, dict(opts, source="coverage"), base)
        result = render(base / "coverage/data.gpkg", tmp / ("categories" + str(level)), "country")
        assert {i["label"] for i in result["legend"]} == wanted
        print("WORLD categories", level, len(result["legend"]), flush=True)
        from fills import test_fills
        test_fills(base, regions)
        for iso, row in sorted(chosen.items()):
            dest = tmp / (iso + str(level))
            prepare(cache, check, check, [row], dict(opts, source="places"), dest)
            target = tmp / (dest.name + "-map")
            result = render(dest / "places/data.gpkg", target)
            img = QImage(str(target / "preview.png"))
            ink = QColor(result["legend"][0]["color"]).rgb()
            assert not img.isNull() and any(img.pixel(x, y) == ink
                    for y in range(0, img.height(), 3) for x in range(0, img.width(), 3))
            print("WORLD points", level, iso, row["name"], result["audit"]["count"], flush=True)
        cache.offline = False
