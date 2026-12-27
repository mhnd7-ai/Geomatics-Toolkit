"""Offline regional validation using immutable provider cache, one row per request."""

import sys, json, time, resource, traceback
from pathlib import Path

sys.path[:0] = [".", "/usr/share/qgis/python/plugins"]
from qgis.core import (
    QgsApplication,
    QgsGeometry,
    QgsMapSettings,
    QgsMapRendererParallelJob,
)
from qgis.PyQt.QtCore import QSize
from survey_tools.globe import fold, key, decode, restore
from survey_tools.globe_data import contacts, regions, geom, record
from survey_tools.globe_prepare import prepare, envelope
from survey_tools.geo_store import Cache
from survey_tools.geo_import import vector
from survey_tools.geo_catalog import recommend

OVERRIDES = {
    "MAR": ("gb", 1),
    "KEN": ("gb", 1),
    "ARE": ("gb", 1),
    "ITA": ("gb", 2),
    "GBR": ("gb", 1),
    "ESP": ("gb", 1),
}
ALIASES = {
    "Buenos Aires Province": "ARG-1295",
    "Lima": "PER-591",
    "Magallanes": "CHL-2692",
    "Santiago Metropolitan Region": "CHL-2698",
    "Central Macedonia": "GRC-2991",
    "Lombardy": "Lombardia",
    "Sicily": "Sicilia",
    "Brittany": "Bretagne",
    "Catalonia": "Cataluña/Catalunya",
    "Andalusia": "Andalucía",
    "Community of Madrid": "Comunidad de Madrid",
    "Nairobi": "Nairobi City",
}


def check():
    pass


def progress(*args):
    pass


def targets():
    for line in Path(__file__).with_name("targets.txt").read_text().splitlines():
        yield line.split("|")


def select(country, request, rows):
    for word in dict.fromkeys([ALIASES.get(request, request), request]):
        candidates = [r for r in rows if fold(word) in map(fold, r["aliases"])]
        if len(candidates) == 1:
            return candidates
        if country == "FRA" and candidates:
            return [
                record(
                    QgsGeometry.unaryUnion([geom(r) for r in candidates]),
                    "ne",
                    country,
                    "region",
                    candidates[0]["version"],
                    "group:" + word,
                    word,
                    url=candidates[0]["url"],
                    members=[r["id"] for r in candidates],
                )
            ]
    raise ValueError(f"Unresolved {request}: {len(candidates)}")


def options(samples, cats):
    epsg = recommend(envelope(samples))
    return dict(
        source="reference",
        categories=cats,
        epsg=6933 if epsg == "geodesic" else int(epsg.split(":")[1]),
        chunk=256,
        memory_mb=32,
        profile="low",
        offline=True,
        download_mb=256,
        max_mb=1600,
        days=90,
        geometry=0,
        dissolve=False,
        atlas=False,
        operation=0,
        fallback="none",
        year=2020,
        duplicates=False,
        preview=500,
    )


def render(path):
    layer = vector(path, {}, check)
    settings = QgsMapSettings()
    settings.setLayers([layer])
    settings.setDestinationCrs(layer.crs())
    settings.setExtent(layer.extent())
    settings.setOutputSize(QSize(320, 200))
    job = QgsMapRendererParallelJob(settings)
    job.start()
    job.waitForFinished()
    if job.errors() or job.renderedImage().isNull():
        raise ValueError("Rendering failed")
    job.renderedImage().save(str(path.parent / "preview.png"))
    del job, settings, layer


def main():
    c = Cache(sys.argv[1], offline=True, max_mb=1600)
    root = Path(sys.argv[2])
    root.mkdir()
    countries, world, errors = contacts(c, check, progress)
    (root / "countries.json").write_text(json.dumps(countries, ensure_ascii=False))
    for cont, iso, *requests in targets():
        if sys.argv[3:] and iso not in sys.argv[3:]:
            continue
        provider, level = OVERRIDES.get(iso, ("ne", 1))
        try:
            rows = regions(c, check, progress, iso, level, provider)
        except Exception:
            traceback.print_exc()
            rows = []
        for i, request in enumerate(requests):
            start = time.monotonic()
            item = dict(
                continent=cont,
                iso=iso,
                country=countries[iso]["name"],
                request=request,
                levels=list(countries[iso]["levels"]),
                provider=provider,
                level=level,
                status="FAILED",
                gui="NOT EXECUTED",
                offline=True,
            )
            try:
                chosen = select(iso, request, rows)
                row = chosen[0]
                item.update(
                    id=row["id"],
                    name=row["name"],
                    version=row["version"],
                    level=row["level"],
                    invalid=row["invalid"],
                )
                opts = options(
                    chosen, ["airports", "roads", ["lakes", "rivers", "ports"][i]]
                )
                preset = decode(
                    json.dumps(
                        dict(schema="atlas/1", regions=[key(row)], settings=opts)
                    )
                )
                selected = restore(preset, chosen)
                dst = root / f"{iso}{i}"
                result = prepare(c, check, progress, selected, opts, dst)
                render(dst / "coverage/data.gpkg")
                for part in result:
                    meta = json.loads(
                        (dst / part["name"] / "metadata.json").read_bytes()
                    )
                    assert meta["sources"] and meta["sha256"] == part["sha256"]
                item.update(
                    epsg=opts["epsg"],
                    counts={r["name"]: r["count"] for r in result[1:]},
                    excluded=sum(r["excluded"] for r in result),
                    status="REAL-DATA BACKEND VERIFIED",
                )
            except Exception as exc:
                item.update(error=str(exc)[:128])
                traceback.print_exc()
            item.update(
                seconds=round(time.monotonic() - start, 3),
                rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            )
            print(json.dumps(item, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    app = QgsApplication([], False)
    app.initQgis()
    from processing.core.Processing import Processing

    Processing.initialize()
    main()
    app.exitQgis()
