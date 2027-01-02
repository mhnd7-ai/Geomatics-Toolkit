"""Self-contained offline dashboard. All external text stays escaped."""

import csv
import html
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from .excel import workbook
from .hospital_engine import baseline, current, encode, session
from .hospital_locations import LAND, POINTS


def snapshot(root, folder):
    from .capmas_health_2024 import OBSERVATIONS, SOURCE

    seed, regions, facets = baseline(folder)
    with session(root) as db:
        rows = current(db, seed)
        regional = {(r["iso3"], r["area"], r["observation_year"]): r for r in regions}
        for i, a, y, b in db.execute("SELECT iso,area,year,body FROM areas"):
            regional[i, a, y] = json.loads(b)
        regions = list(regional.values())
        events = [
            dict(scope=s, source=k, attempt=t, success=u, **json.loads(v))
            for s, k, t, u, v in db.execute(
                "SELECT * FROM checks ORDER BY stamp,source"
            )
        ]
        queue = [
            dict(stamp=t, **json.loads(body))
            for t, body in db.execute(
                "SELECT stamp,body FROM queue ORDER BY stamp DESC"
            )
        ]
        history = [
            {
                "iso3": k,
                "year": x["year"],
                "count": x["hospitals"],
                "publisher": x["publisher"],
                "basis": x["status"],
                "sha256": x["sha256"],
                "source_url": x["source_url"],
            }
            for k, x in seed.items()
            if x["hospitals"] != ""
        ]
        for iso, year, body, t in db.execute("SELECT * FROM editions ORDER BY stamp"):
            r = json.loads(body)
            history.append(
                {
                    "iso3": iso,
                    "year": year,
                    "count": r["hospitals"],
                    "publisher": r["publisher"],
                    "sha256": r["sha256"],
                    "source_url": r["source_url"],
                    "stamp": t,
                }
            )
    countries = []
    live = {
        code: x["success"]
        for x in events
        for code in x["verified"]
        if x["state"] == "live"
    }
    for iso, r in sorted(rows.items()):
        x, y, ar = POINTS[iso]
        valid = r["status"] == "annual series"
        groups = {
            a["category"]: a["value"]
            for a in facets
            if a["iso3"] == iso and a["year"] == r["year"]
        }
        if (
            iso == "EGY"
            and valid
            and r["year"] == OBSERVATIONS["year"]
            and r["sha256"] == SOURCE["sha256"]
            and r["hospitals"] == OBSERVATIONS["value"]
        ):
            for sector, entry in OBSERVATIONS["sectors"].items():
                groups.setdefault(sector, entry["hospitals"])
        if iso == "MYS" and r["year"] == 2023:
            groups.update(ministry=138, university=7, military=5, private=212)
        if iso == "BLZ" and r["year"] == 2010:
            groups.update(government=7, private=8)
        countries.append(
            {
                "iso3": iso,
                "country": r["country"],
                "arabic": ar,
                "hospitals": r["hospitals"] if r["hospitals"] != "" else None,
                "observation_year": r["year"] if valid else None,
                "publication_only": r["year"] if not valid else "",
                "status": r["status"],
                "scope": r["scope"],
                "publisher": r["publisher"],
                "definition": r["definition"],
                "source_url": r["source_url"],
                "retrieved": r["retrieved"],
                "last_verified": live.get(iso),
                "sha256": r["sha256"],
                "reason": r["missing_reason"],
                "old": bool(valid and datetime.now(timezone.utc).year - r["year"] > 5),
                "categories": encode(groups),
                "lon": x,
                "lat": y,
            }
        )
    return {
        "countries": countries,
        "summary": dict(Counter(x["status"] for x in countries)),
        "sources": events,
        "review": queue,
        "history": history,
        "regional": regions,
    }


def esc(value):
    return html.escape(str(value if value is not None and value != "" else "—"))


def page(data):
    points = []
    lines = []
    rows = data["countries"]
    n = sum(r["hospitals"] is not None for r in rows)
    failed = [
        x for x in data["sources"] if x["state"] in ("failed", "no matching rows")
    ]
    for r in rows:
        code = r["iso3"]
        style = (
            "gap"
            if r["hospitals"] is None
            else "old"
            if r["old"] or not r["observation_year"]
            else "ok"
        )
        points.append(
            f'<a href="#{code}"><circle cx="{3 * (180 + r["lon"]):.2f}" cy="{3 * (90 - r["lat"]):.2f}" r="3.9" class="{style}"><title>{code} · {esc(r["country"])} · {esc(r["hospitals"])}</title></circle></a>'
        )
        cells = "".join(
            "<td>" + esc(r[k]) + "</td>"
            for k in [
                "iso3",
                "country",
                "arabic",
                "hospitals",
                "observation_year",
                "publication_only",
                "categories",
                "scope",
                "status",
                "retrieved",
                "last_verified",
            ]
        )
        link = esc(r["publisher"])
        if r["source_url"].startswith("https://"):
            link = f'<a rel="noreferrer" href="{esc(r["source_url"])}">{link}</a>'
        lines.append(
            f'<tr id="{code}" class="{style}">{cells}<td>{link}</td><td>{esc(r["definition"] or r["reason"])}</td></tr>'
        )
    more = []
    for title, items in [
        ("Source failures · أعطال المصادر", failed),
        ("Review · للمراجعة", data["review"]),
        ("History · التغييرات", data["history"]),
        ("Checks · الفحوصات", data["sources"]),
        ("Regions · المناطق", data["regional"]),
    ]:
        if items:
            fields = list(dict.fromkeys(k for item in items for k in item))
            content = (
                "<section><table><thead><tr>"
                + "".join("<th>" + esc(k) + "</th>" for k in fields)
                + "</tr></thead><tbody>"
            )
            content += (
                "".join(
                    "<tr>"
                    + "".join(
                        "<td>"
                        + esc(
                            encode(item[k])
                            if isinstance(item.get(k), (dict, list))
                            else item.get(k)
                        )
                        + "</td>"
                        for k in fields
                    )
                    + "</tr>"
                    for item in items
                )
                + "</tbody></table></section>"
            )
        else:
            content = "None · لا يوجد"
        more.append(
            f"<details><summary>{title} ({len(items)})</summary>"
            + content
            + "</details>"
        )
    return (
        """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'">
<title>Hospital coverage · تغطية المستشفيات</title>
<style>body{max-width:1200px;margin:auto;padding:2vw;background:#f4f7fb;color:#152e47;font:16px/1.5 system-ui}svg{background:#102c44;border-radius:14px;width:100%}path{fill:#45637b}circle{stroke:#112739;stroke-width:1}circle.ok{fill:#59e0b6}circle.old{fill:#ffcd64}circle.gap{fill:#e7ecff}circle:hover{stroke:white;stroke-width:4}a{color:#155982}section{overflow:auto;max-height:65vh}table{border-collapse:collapse;background:white;font-size:14px}td,th{padding:10px;border-bottom:1px solid #ddd}tr:target{background:#ccffec}th{position:sticky;top:0;background:#123657;color:white}td:nth-child(4){font-weight:bold}td:last-child{min-width:260px}input,select,button,summary{font:inherit;padding:8px;max-width:100%;margin:4px;background:white;border:1px solid #809ab3;border-radius:7px}summary,button{cursor:pointer}details td{min-width:100px;max-width:340px;overflow-wrap:anywhere}pre{white-space:pre-wrap;overflow-wrap:anywhere}</style>
<h1>Hospital coverage · تغطية المستشفيات</h1>"""
        + f"""<strong>{n}/{len(rows)} ({100 * n / len(rows):.1f}%) with values · دول لها قيمة &nbsp; {len(rows) - n} gaps · دول ناقصة &nbsp; {len(failed)} source alerts · تنبيهات المصادر</strong>
<p>Green / أخضر ≤ 5 years · Gold / ذهبي older or publication only · White / أبيض unknown. Natural Earth label points, not facilities or boundaries. نقاط تمثيلية للدول فقط.</p>
<svg viewBox="0 0 1080 540"><path d="{LAND}"/>{"".join(points)}</svg>"""
        + """
<p>Do not sum overlapping categories. Check publisher rights before sharing. لا تجمع التصنيفات المتداخلة. راجع حقوق النشر قبل المشاركة.</p>
<button id="direction">العربية ↔ English</button><input type="search" id="filter" placeholder="Country / الدولة / ISO3"><select id="show"><option value="">All · الكل</option><option value="gap">Missing · ناقص</option><option value="old">Older · قديم</option><option value="ok">Recent · حديث</option></select>
<section><table><thead><tr>"""
        + "".join(
            "<th>" + x + "</th>"
            for x in (
                "ISO",
                "Country",
                "الدولة",
                "Hospitals / مستشفيات",
                "Year / الرصد",
                "Publication only / نشر فقط",
                "Categories / الفئات",
                "Scope / النطاق",
                "Status / الحالة",
                "Retrieved / الاسترجاع",
                "Verified online / تحقق حي",
                "Source / المصدر",
                "Definition or gap / التعريف أو السبب",
            )
        )
        + "</tr></thead><tbody>"
        + "".join(lines)
        + "</tbody></table></section>"
        + "".join(more)
        + """
<script>
const q=document.getElementById('filter'),s=document.getElementById('show');
function filterRows(){for(const r of document.querySelectorAll('body>section tbody tr'))r.hidden=(s.value&&r.className!==s.value)||!Array.from(r.cells).slice(0,3).some(c=>c.textContent.toLowerCase().includes(q.value.trim().toLowerCase()))}
q.oninput=s.onchange=filterRows;
document.getElementById('direction').onclick=()=>document.body.dir=document.body.dir==='rtl'?'ltr':'rtl';
for(const a of document.querySelectorAll('svg a'))a.onclick=()=>{q.value=s.value='';filterRows()};
</script></html>"""
    )


def export(data, destination, check=lambda: None, spatial=False):
    dest = Path(destination)
    dest.parent.mkdir(parents=True, exist_ok=True)
    fields = list(data["countries"][0])
    with TemporaryDirectory(dir=dest.parent) as tmp:
        stage = Path(tmp) / "report"
        stage.mkdir()
        (stage / "index.html").write_text(page(data), encoding="utf8")
        (stage / "hospital.json").write_text(encode(data), encoding="utf8")
        with (
            (stage / "hospital.csv").open("x", encoding="utf-8-sig", newline="") as f,
            workbook(stage / "hospital.xlsx", fields) as excel,
        ):
            writer = csv.writer(f, lineterminator="\n")
            writer.writerow(fields)
            for record in data["countries"]:
                check()
                values = [record[k] for k in fields]
                excel(values)
                writer.writerow(
                    [
                        "'" + v
                        if isinstance(v, str)
                        and v.strip().startswith(("=", "+", "-", "@"))
                        else v
                        for v in values
                    ]
                )
        if spatial:
            from .hospital_spatial import render

            render(data, stage, check)
        check()
        if dest.exists() or dest.is_symlink():
            raise FileExistsError(dest)
        stage.rename(dest)
