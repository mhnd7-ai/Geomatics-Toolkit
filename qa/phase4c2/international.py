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
        targets = {"EG-SIN", "JP-46", "DE-SN", "BR-RS", "MX-SON", "AU-WA"} if level else set()
        samples = {}
        with archive(cache, url, check, check) as (layer, receipt):
            for feature in layer.getFeatures():
                v = fields(feature)
                iso = v.get("adm0_a3")
                region = v.get("iso_3166_2")
                if region in targets:
                    sample = record(feature.geometry(), "ne", iso, level, receipt["sha256"],
                                    v["adm1_code"], v["name"], url=url)
                    assert not sample["invalid"] and region not in samples
                    samples[region] = sample
                if iso not in wanted or iso in chosen:
                    continue
                code = v.get("adm1_code") if level else iso
                name = v.get("name") if level else v.get("admin")
                if code and name:
                    row = record(feature.geometry(), "ne", iso, level, receipt["sha256"],
                                 code, name, url=url)
                    if not row["invalid"]:
                        chosen[iso] = row
                if len(chosen) == len(wanted) and not targets:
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
        if level:
            assert set(samples) == targets, targets - samples.keys()
            assert len({r["iso"] for r in samples.values()}) == 6
            if {r["id"] for r in regions} != {r["id"] for r in samples.values()}:
                base = tmp / "named-regions"
                base.mkdir()
                test_fills(base, [samples[k] for k in sorted(samples)])
            mapped = render(base / "data/features/data.gpkg", base / "shared",
                            "amount", proportional=True, size=12, reference_maximum=16, minimum_mm=1)
            assert mapped["legend"][0]["count"] == 6
            assert mapped["visibility"]["overlapping"] == 0
            image = QImage(str(base / "shared/preview.png"))
            # Two circles at each of 3, 6 and 9 mm. Check the total solid area
            # against the theoretical area, allowing for antialiased edges.
            blue = QColor("#2166ac").rgb()
            area = sum(image.pixel(x, y) == blue for x in range(1400) for y in range(1000))
            assert 3900 < area < 4500, area
            print("4C.3-D international solid area", area, flush=True)
            print("4C.3-D Natural Earth synthetic counts", receipt["sha256"],
                  sorted(samples), flush=True)
        from acceptance import validate
        validate(base, list(samples.values()) if level else regions, "ADM" + str(level),
                 samples if level else chosen, receipt["sha256"])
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
