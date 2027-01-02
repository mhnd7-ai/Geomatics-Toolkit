# Global coverage expansion · F8.2.6-A · Experimental

Run **surveytools:country_coverage** in QGIS Processing with a new output folder.
Inspect **gaps.csv** by ISO3 first. Open **matrix.csv** for individual observations.
Keep **coverage.json** alongside the original wide tables. Enable REPORTS to fetch
up to 195 additional HOT summaries. Leave it off for faster statistical queries.
Select OFFLINE to reuse the same cache. Blank values mean no accepted observation.
Check failures, dates, stale warnings and source notes before comparing places.

في صندوق المعالجة شغّل **surveytools:country_coverage** واختار مجلد جديد.
افتح **gaps.csv** لمعرفة الفجوات و**matrix.csv** لمراجعة السنة والوحدة والمصدر.
فعّل REPORTS لو محتاج أعداد عناصر الخريطة، وOFFLINE لاستعمال النسخ المحلية.
الفراغ مش صفر. أعداد الخرائط وسجلات المنشآت ما تثبتش إجمالي مستشفيات البلد.
راجع سنة كل مؤشر قبل المقارنة، خصوصاً مؤشرات التعليم القديمة.

## Measured availability

[Baseline](coverage825.md) · [195-country gaps](coverage826/gaps.csv) ·
[Observations](coverage826/matrix.csv) · [URLs, digests and gaps by ISO](coverage826/sources.json)

| Indicator | F8.2.5 | This capture |
|---|---:|---:|
| Population |195|195|
| Hospital beds per 10,000 |191|191|
| Doctors |192|192|
| Nurses and midwives |192|192|
| Gross primary enrolment |185|193|
| National hospital total |63|68|
| Countries with regional rows |6|35|

Every previous gap was screened against OECD and WHO Europe by ISO and
against the HDX catalogue by country group. The 190 office and five contextual
links remain leads. The run found 133 additional HDX dataset-country associations
in 68 countries. Association does not validate scope or imply a working national
connector. No arbitrary resource URLs are followed. This was a bulk screen, not
an exhaustive review of every ministry. Filter gaps.csv for a blank hospitals
cell to reproduce all 127 outstanding countries.

| Newly accepted national total | Year | Hospitals | Check |
|---|---:|---:|---|
| China |2024|38,710|NHC table 1, public plus private|
| Indonesia |2023|3,155|Kemenkes annex 8.a, 38 provinces, 2,636 general plus 519 specialized|
| Jordan |2024|120|DOS table 14.11, 12 governorates and three sectors, 16,325 beds|
| Saudi Arabia |2024|516|GASTAT p.1, Riyadh and Makkah are partial regional examples|
| United Arab Emirates |2023|175|FCSC, 119 private plus 56 government|

The five additions and CAPMAS are direct national sources. OECD supplies 48
and WHO Europe 14 compiled totals. Sixteen observations predate 2021.
The PDF adapters validate SHA-256 against reviewed transcriptions. New editions
require review. Dates in URLs are not publication dates. A source digest
authenticates matching bytes only. Unknown dates remain blank and unknown terms
require publisher review. Regional names follow each publication. No boundary
vintage, polygon equivalence or full regional coverage is implied.

- UIS archive adds AFG, BLR, CAF, LBY, MMR, PRK, SDN and YEM (2006–2019).
  DJI and VAT remain missing. Archive values cannot displace newer observations.
- PAHO Core Indicators 2026 provides both-sector bed counts for 22 countries
  and ICU beds for 21. Eurostat supplies 27 national and 245 regional
  available-bed counts. Keep ESTAT flags for breaks, estimates and differing
  definitions. Use the statistical region codes for the indicated years.
- UNICEF MNCH_INSTDEL covers 168 in-scope countries, national percentages only.
  Conflicting same-year values are excluded. This measures service use.
- eHealth Africa via HDX, CC BY, 2020 snapshot, covers 46,146 unique record IDs
  in 774 Nigerian local government areas. Service categories include teaching
  hospitals, laboratories and pharmacies. Only explicit Functional tags enter
  marked_functional_records. Records include unknown status and veterinary
  facilities. Do not sum scopes or infer an operational count.
- Malaysia and Pakistan public figures, Mongolia private counts, Ecuador
  inpatient establishments and Singapore MOH hospital categories stay separate.
  India's state sum exceeds the published figure by 1,967 and remains flagged.
- © OpenStreetMap contributors via HOT, [ODbL](https://www.openstreetmap.org/copyright).
  All 195 summaries reported hospital tags, 192 clinic, 190 pharmacy and
  26 laboratory. Unlisted tags stay unknown. No building, satellite, density,
  model or directory entry fills a missing hospital total.

## Reproduction and limits

From the repository root use new output directories.

```sh
PYTHONPATH=. python qa/phase4c4/coverage826.py CACHE LIVE --reports
PYTHONPATH=. python qa/phase4c4/coverage826.py CACHE REPLAY --reports --offline
cmp LIVE/matrix.csv REPLAY/matrix.csv
cmp LIVE/gaps.csv REPLAY/gaps.csv
PYTHONPATH=. python qa/phase4c4/coverage826.py CACHE REVIEW --review local.pdf
```

Review mode is local only, up to 16 MiB. It identifies candidate text for
human validation across languages, including Arabic, Chinese and Latin scripts.
It handles CSV, XLSX (optional openpyxl), JSON records, GeoJSON and ArcGIS
attributes, simple XML/SDMX/GML including saved WFS responses, HTML rows,
GeoPackage attributes (OGR), PDF text (Poppler) and scanned page images
(Tesseract with installed language packs, e.g. --language ara+eng).
Use trusted public extracts. Review snippets can contain source attributes.
OCR does not populate statistics. There is no generic live WFS crawler.
The existing atlas can still use mapped layers and modeled surfaces independently.
No new imagery classifier or implicit fallback to a geospatial provider was added.

Discovery probes outside the accepted feeds included Bahrain MOH (403),
Qatar PPC (502), Bangladesh DGHS (upstream timeout), Thailand NSO (CloudWAF
HTML instead of the statistical table), Oman NCSI (incomplete PDF without a
trailer), and WHO EMRO term 29 and Eurostat hlth_rs_hos (404). WHO hospital
density cannot provide exact totals. No verified general hospital count feed
was established here for the other WHO regions, AU or ASEAN. Future adapters
need documented sector coverage, period, units and reuse terms.
