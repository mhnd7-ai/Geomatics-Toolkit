"""Portable locality index generated from the same scoped observations as matrix.csv."""

import json

from .coverage_matrix import NAMES
from .service_codes import CODES

PAGE = r"""<!doctype html>
<html lang="ar" dir="rtl"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>دليل الخدمات | Geomatics Toolkit</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f2f5f3;color:#122f36;font:16px/1.65 system-ui,sans-serif}
header{background:#083342;color:white;border-bottom:5px solid #dc9e40}
main,header>div{max-width:1110px;margin:auto;padding:22px}small{color:#506873}header small{color:#99e5d9}
h1,h2,p{margin:0 0 9px}h1{font-size:clamp(25px,4vw,36px)}input,select,button{font:inherit;border:1px solid #b0c9c7;background:white;color:inherit;border-radius:8px;padding:10px;width:100%}
nav{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-bottom:17px}label{font-size:15px}#items{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(288px,100%),1fr));gap:12px}
article{background:white;border:1px solid #d6e4e1;border-top:4px solid #187567;border-radius:8px;padding:16px;overflow-wrap:anywhere}
article.alt{border-top-color:#cd902f}strong{font-size:26px;display:block}a{color:#12625c}button{cursor:pointer;width:auto}#status{margin-bottom:15px}#place{height:48px;padding-block:3px}
@media(max-width:620px){nav{grid-template-columns:1fr}main,header>div{padding:14px}}
@media print{nav,button{display:none}article{break-inside:avoid}}
</style>
<header><div><small>GEOMATICS TOOLKIT &nbsp; / &nbsp; دليل الخدمات</small>
<h1>استكشف بيانات مكان</h1><p>ابحث باسم الدولة أو رمزها أو المنطقة المتاحة. اختر المكان لعرض مصادره وسنوات الرصد.</p>
<input type="search" id="query" aria-label="ابحث عن مكان" placeholder="مصر، الإسكندرية، Cairo، BRN …" dir="auto" style="color:#12353e"></div></header>
<main><nav><label>المكان <span id="size"></span><select id="place" dir="auto"></select></label>
<label>تصفية المؤشرات<input id="filter" type="search" placeholder="مستشفيات، مدارس، airports …" dir="auto"></label></nav>
<h2 id="title"></h2><p id="status" role="status"></p>
<p>الأرقام حسب نطاق كل مصدر. لا تجمع السجلات مع الإجماليات الرسمية. غياب الرقم لا يعني صفرًا. بيانات المدن قد تقتصر على مطارات الرحلات المنتظمة.</p>
<section id="items"></section><p><button id="print">طباعة البطاقة</button></p>
</main>
<script>
"use strict";
const [places,sources,stamp,partial]=__DATA__;
const el=id=>document.getElementById(id),sel=el("place");
const labels={mosques:"المساجد",church_buildings:"مباني الكنائس",power_stations:"محطات الكهرباء",water_towers:"أبراج المياه",wastewater_plants:"محطات الصرف الصحي",hotels:"الفنادق",restaurants:"المطاعم",restaurants_cafes:"المطاعم والمقاهي",industrial_parks:"المناطق الصناعية",factories:"المصانع",bridges:"الجسور",roads:"الطرق",bus_stations:"محطات الحافلات",bus_stops:"مواقف الحافلات",tram_stops:"محطات الترام",electricity_access_pct:"السكان المتاح لهم الكهرباء",basic_drinking_water_pct:"السكان المتاح لهم مياه شرب أساسية",basic_sanitation_pct:"السكان المتاح لهم صرف صحي أساسي",hospitals:"المستشفيات",schools:"المدارس",universities:"الجامعات",public_universities:"الجامعات الحكومية",private_universities:"الجامعات الخاصة",ahliyya_universities:"الجامعات الأهلية",technological_universities:"الجامعات التكنولوجية",population:"السكان",museums:"المتاحف",art_museums:"متاحف الفنون",archaeological_sites:"المواقع الأثرية",historical_sites:"المواقع التاريخية",public_schools:"المدارس الحكومية",private_schools:"المدارس الخاصة",international_schools:"المدارس الدولية",libraries:"المكتبات",sports_facilities:"المنشآت الرياضية",sports_venues:"المنشآت الرياضية",cultural_centers:"المراكز الثقافية",ports:"الموانئ",police_stations:"أقسام الشرطة",fire_stations:"محطات الإطفاء",post_offices:"مكاتب البريد",banks:"البنوك",railway_stations:"محطات السكك الحديدية",airports:"المطارات",scheduled_airports:"مطارات الرحلات المنتظمة",colleges:"الكليات",stadiums:"الملاعب",training_institutes_and_centers:"معاهد ومراكز التدريب",world_heritage_properties:"مواقع التراث العالمي"};
const norm=s=>s.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f\u064b-\u065f]/g,'').replace(/[أإآ]/g,'ا').replace(/ة/g,'ه').trim();
const aliases={alexandria:'الإسكندرية',cairo:'القاهرة',asyut:'أسيوط',luxor:'الأقصر',aswan:'أسوان',hurghada:'الغردقة',amman:'عمان','hong kong':'هونج كونج هونغ كونغ'};
let display;
try{display=new Intl.DisplayNames(['ar'],{type:'region'})}catch{}
const names=places.map(([iso,cc,name,level,area])=>{
 const ar=display?display.of(cc):name;
 const kind=({national:'الدولة',governorate:'محافظة',region:'منطقة',municipality:'مدينة أو بلدية',district:'مقاطعة',province:'إقليم'})[level]||level;
 const title=[area,kind,ar===name?name:ar+' · '+name,iso].filter(Boolean).join(' — ');
 return [title,norm(title+' '+level+' '+cc+' '+(aliases[area.split(' / ').pop().toLowerCase()]||''))];
});
function line(parent,tag,text){const node=document.createElement(tag);node.textContent=text;node.dir='auto';parent.append(node);return node}
function show(){
 const list=el('items');list.replaceChildren();
 const index=sel.value;
 el('title').textContent=index===''?'لا توجد نتائج':names[index][0];
 if(index===''){el('status').textContent='';return}
 const q=norm(el('filter').value);
 for(const [key,value,unit,year,scope,ref,flag] of places[index][5]){
 const [publisher,url,when]=sources[ref];
 const short=key.replace(/^(wd|registry|directory)_/,'');
 const prefix=key.startsWith('wd_')?'سجلات ويكي بيانات · ':key.startsWith('registry_')?'سجل حكومي · ':key.startsWith('directory_')?'دليل · ':'';
 const label=prefix+(labels[short]||short.replaceAll('_',' '));
 if(!norm([key,key.replaceAll('_',' '),label,scope,publisher].join(' ')).includes(q))continue;
 const box=document.createElement('article');
 const scopeName=({'official national statistics':'إحصاء وطني رسمي','official administrative statistics':'إحصاء إداري رسمي','international compilation':'تجميع دولي','international estimate':'تقدير دولي','government registry':'سجل حكومي','community inventory':'سجلات مجتمعية','community directory':'دليل مجتمعي','official estimate':'تقدير رسمي'})[scope]||scope;
 if(/community|registry|directory|inventory|mapped/i.test(scope))box.className='alt';
 line(box,'b',label||key.replaceAll('_',' '));
 line(box,'strong',Number(value).toLocaleString('en-US')+' '+(unit==='count'?'':unit==='people'?'نسمة':unit==='percent'?'%':unit));
 line(box,'div',year?'سنة الرصد '+year:'سنة الرصد غير متاحة');
 line(box,'div',key+' · '+scopeName);
 const a=line(box,'a',publisher);
 if(/^https:\/\//i.test(url)){a.href=url;a.rel='noopener noreferrer';a.target='_blank'}
 line(box,'div',when?'تاريخ الاطلاع '+when:'');
 line(box,'small',flag);
 list.append(box);
 }
 el('status').textContent=list.childElementCount+' مؤشر · '+stamp+(partial?' · التغطية جزئية':'');
}
function search(){
 const terms=norm(el('query').value).split(/\s+/);
 const frag=document.createDocumentFragment();
 names.forEach(([title,s],i)=>{if(terms.every(t=>s.includes(t)))frag.append(new Option(title,i))});
 sel.replaceChildren(frag);el('size').textContent='('+sel.length+')';show();
}
el('query').oninput=search;sel.onchange=show;el('filter').oninput=show;el('print').onclick=()=>window.print();
search();
{const i=places.findIndex(r=>r[0]==='EGY'&&!r[4]);if(i>=0){sel.value=String(i);show()}}
</script></html>"""


def write_cards(path, records, stamp, partial=True):
    groups = {(i, "national", ""): [] for i in CODES}
    refs = {}
    for r in records:
        if r["value"] is None or r["iso3"] not in CODES:
            continue
        area = r.get("area_name") or r.get("area") or ""
        code = r.get("area")
        if code and code != area:
            area = code + " / " + area
        k = (r["iso3"], r["administrative_level"], area)
        source = (
            r["publisher"],
            r.get("source_url") or "",
            (r.get("retrieval_date") or "")[:10],
        )
        groups.setdefault(k, []).append(
            [
                r["indicator"],
                r["value"],
                r["unit"],
                r["observation_year"],
                r["source_category"],
                refs.setdefault(source, len(refs)),
                r["validation_status"],
            ]
        )
    for items in groups.values():
        items.sort(
            key=lambda row: (
                row[0].startswith(("wd_", "directory_", "osm_")),
                row[0].startswith("registry_"),
            )
        )
    places = [
        [i, CODES[i][0], NAMES[i], level, area, items]
        for (i, level, area), items in sorted(
            groups.items(), key=lambda x: (bool(x[0][2]), x[0])
        )
    ]
    raw = json.dumps(
        [places, list(refs), stamp, partial],
        ensure_ascii=False,
        allow_nan=False,
        separators=(",", ":"),
    )
    path.write_text(
        PAGE.replace("__DATA__", raw.replace("<", r"\u003c")), encoding="utf8"
    )


def export_current(db, root, day, check):
    """Refresh the standalone view from accepted records, including last good rows."""
    from pathlib import Path
    from tempfile import TemporaryDirectory

    from .resilience import replace

    def records():
        for i, (payload,) in enumerate(
            db.execute("SELECT payload FROM current ORDER BY id")
        ):
            if i % 256 == 0:
                check()
            yield json.loads(payload)

    with TemporaryDirectory(dir=root) as work:
        source = Path(work) / "places.html"
        write_cards(source, records(), day)
        check()
        replace(source, root / source.name, check)
        return source.name
