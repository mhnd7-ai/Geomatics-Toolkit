"""Data notices are separate from licensing of the plugin itself."""

import json
import textwrap

LINKS = {
    "OpenStreetMap": "https://www.openstreetmap.org/copyright",
    "Overpass API": "https://www.openstreetmap.org/copyright",
    "HDX": "https://data.humdata.org/dataset/cod-ab-egy",
    "Natural Earth": "https://www.naturalearthdata.com/about/terms-of-use/",
    "HydroSHEDS": "https://www.hydrosheds.org/page/license",
    "Copernicus": "https://registry.opendata.aws/copernicus-dem/",
    "WorldPop": "https://hub.worldpop.org/",
    "ESA": "https://esa-worldcover.org/en/data-access",
    "geoBoundaries": "https://www.geoboundaries.org/api.html",
}
STALE = "Expired cached data. Freshness unknown / بيانات منتهية الصلاحية، حداثتها غير مؤكدة"
FIELDS = "freshness name dataset version url license_url license attribution retrieved published coverage operation conditions".split()


def freshness(record):
    receipts = [record, record.get("receipt"), record.get("catalog"),
                *record.get("receipts", []), *(t.get("receipt") for t in record.get("tiles", []) if isinstance(t,dict))]
    if any(isinstance(r, dict) and (r.get("stale") or r.get("freshness") == "stale")
           for r in receipts):
        return "stale"
    return record.get("freshness")


def manifest(records):
    sources = []
    warnings = set()
    for record in records:
        for item in record.get("sources") or [record]:
            if not isinstance(item, dict):
                item = {}
            row = {
                k: item.get(k) if isinstance(item.get(k), str) else None for k in FIELDS
            }
            if freshness(item) == "stale" or freshness(record) == "stale":
                row["freshness"] = "stale"
                warnings.add(STALE)
            name = row["name"] = row["name"] or "Local"
            row["license_url"] = row["license_url"] or LINKS.get(name)
            row["conditions"] = (
                row["conditions"] or "Review provider terms before redistribution"
            )
            if row not in sources:
                sources.append(row)
            if not row["license_url"] or not row["license"]:
                warnings.add("Unresolved rights. Do not redistribute without review.")
    licenses = {r["license"] for r in sources}
    if len(licenses) > 1:
        warnings.add(
            "Mixed licences. Resolve compatibility and any database share-alike obligations."
        )
    return dict(
        sources=sources, warnings=sorted(warnings), redistribution_cleared=False
    )


def credits(folder, layers, check):
    from .geo_engine import lineage
    from .pages import text, pdf, paint

    records = [lineage(layer, check) for layer in layers if layer is not None]
    if not any("metadata_sha256" in r for r in records):
        return
    report = manifest(records)
    (folder / "credits.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf8"
    )
    lines = []
    for i, r in enumerate(report["sources"], 1):
        for value in [
            f"{i}. {r['name'] or 'Local'} · {r['dataset'] or ''}",
            r["attribution"],
            r["retrieved"],
            STALE if r["freshness"] == "stale" else None,
            r["version"],
            r["license"],
            r["license_url"],
            r["conditions"],
        ]:
            if value:
                lines.extend(textwrap.wrap(str(value), 62))
        lines.append("")
    lines.extend(report["warnings"])
    with pdf(folder / "credits.pdf") as (writer, painter):
        for pos in range(0, len(lines), 34):
            check()
            if pos and not writer.newPage():
                raise OSError("Credits pagination failed")

            def draw(p):
                text(
                    p,
                    100,
                    100,
                    1900,
                    85,
                    "Sources and rights | المصادر وحقوق الاستخدام",
                    50,
                )
                text(
                    p,
                    100,
                    205,
                    1900,
                    70,
                    "راجع ترخيص كل مصدر قبل إعادة النشر",
                    38,
                    rtl=True,
                )
                for i, line in enumerate(lines[pos : pos + 34]):
                    text(
                        p,
                        100,
                        320 + i * 73,
                        1900,
                        67,
                        line,
                        32,
                        rtl=any("\u0600" <= c <= "\u06ff" for c in line),
                    )

            paint(painter, draw, 2100, 2970)
