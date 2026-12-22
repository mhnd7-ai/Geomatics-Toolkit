"""Supplemental offline tests on the provider cache used by world.py."""

from world import (
    Cache,
    contacts,
    check,
    progress,
    regions,
    recommend,
    envelope,
    targets,
    select,
    OVERRIDES,
    QgsApplication,
    sys,
    json,
)
from survey_tools.geo_spatial import boxes


def run(c):
    countries, world, _ = contacts(c, check, progress)
    for iso in "FJI GRL ISL MDV SGP VAT LSO ATA".split():
        items = [r for r in world if r["iso"] == iso]
        info = dict(
            iso=iso,
            levels=list(countries.get(iso, {}).get("levels", {})),
            overview=len(items),
        )
        try:
            children = regions(c, check, progress, iso, 1, "ne")
            info["ne1"] = len(children)
            items = items or children
        except Exception as e:
            info["reason"] = str(e)
        if items:
            info.update(
                extent=envelope(items),
                crs=recommend(envelope(items)),
                invalid=sum(r["invalid"] for r in items),
            )
        print(json.dumps(info), flush=True)
    assert len(boxes([179, -18, -179, -17])) == 2
    for _, iso, name, *_ in targets():
        provider, level = OVERRIDES.get(iso, ("ne", 1))
        if f"ADM{level + 1}" not in countries[iso]["levels"]:
            print(iso, "Next level not catalogued")
            continue
        try:
            parent = select(
                iso, name, regions(c, check, progress, iso, level, provider)
            )[0]
            children = regions(c, check, progress, iso, level + 1, "gb", parent)
            print(
                iso,
                name,
                len(children),
                "spatial candidates",
                sum(r["candidate"] for r in children),
                flush=True,
            )
        except Exception as e:
            print(iso, name, str(e)[:120], flush=True)


if __name__ == "__main__":
    app = QgsApplication([], False)
    app.initQgis()
    run(Cache(sys.argv[1], offline=True, max_mb=3000))
    app.exitQgis()
