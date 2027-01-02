# Hospital C · Local extraction and validation

[Matrix (195)](matrix/hospital_matrix.csv) · [JSON](matrix/hospital_matrix.json) · [95 gaps](matrix/gaps.csv) · [Research leads](research.json) · [Prior decisions](../hospitalB/README.md) · [Local log](local.txt)

Hospital A had 88 populated rows, B had 98 and C has 100. This includes international compilations and historical data. Kiribati and Tuvalu still have publication periods only. No OCR, AI, building or OSM output was promoted. The 175 target was missed. Retain the previous country dossiers for gaps. These targeted follow-ups do not constitute a new search of every publisher.

|Reviewed addition|Year|Derivation and scope|
|---|---|---|
|[Malaysia MOH, Health Facts 2024](https://www.moh.gov.my/images/04-penerbitan/health-facts/Health_Facts_2024_updt_23012025.pdf#page=2)|2023|Section 5, Number column, Hospital rows across government and licensed private panels. MOH 138 + army 5 + university 7 + private 212 = **362**. The MOH subtotal of 149 also contains 11 Special Medical Institutions, some with hospital names. Exclude that distinct class, hospices, maternity and nursing homes. This is a definition-specific derived count, not a publisher total of inpatient sites. PDF SHA-256 a008a7432c8d9210ebe5554c43b50f9a0ef224fbfdab11b4cab4589195dc2bcf.|
|[Belize Ministry of Finance, offering memorandum](https://mof.gov.bz/wp-content/uploads/2023/09/belize-offering-memorandum-final.pdf#page=41)|2010|Indexed text p.41 ties the ownership split to 31 December 2010. One main referral, three regional and three district facilities constitute the seven public hospitals. Add eight private hospitals for **15**. The approximate 360 is beds. Historical derived evidence from the indexed publication only. Direct retrieval returned 404. No PDF checksum or claim of present availability.|

The two reviewed transcriptions are explicit catalogue entries. The Ministry links and definitions are stored with their years in hospital_national.py. The matrix checksum covers the transcribed record, not necessarily a file. The offline audit reused the B ledger in two successive additions. Its changed counter describes only the final transaction. test_hospital_sources verifies the complete before/after year and value sets.

## Processing

Use **Extract hospital evidence for review** (surveytools:hospital_extract) on a local file and choose a new directory. Specify one ISO3, public citation, optional fallback observation year, calendar and decimal convention. Only provide a year when supported by the publication. Buddhist years in the supported range subtract 543. Hijri and Solar Hijri keep the original year without guessing a Gregorian year. Check decimal conventions manually. Headings and aliases are heuristic. Rows may be incomplete or ambiguous. Review every reading in review.jsonl including the numerator, sector, geographic scope, original field, document fingerprint and locator.

* Auto detects file extensions. Use the format selector for complete ArcGIS feature query, CKAN DataStore, REST results, SDMX structure-specific XML or WFS responses. Generic XML expects row children. JSON expects an array of records. Use the existing hospital_tables.retrieve for approved cached endpoints. No remote input is fetched by these tools.
* UTF-8 CSV, rectangular HTML tables, simple XLSX worksheets, GeoJSON, GeoPackage, Shapefile and legacy XLS via compatible GDAL drivers. Keep sidecars together. Shapefile fingerprint combines component hashes. No nested archives, merged HTML headers or XLSX formulas. ZIP members use the existing traversal and size checks. Use trusted documents. Most inputs are capped at 64 MiB, JSON/XML/HTML at 8 MiB.
* PDF requires local Poppler tools. For images, use Tesseract with installed language data, e.g. eng+ara. Automatic mode checks the text layer, so choose always for scans with decorative text. Select page numbers separated by commas. Up to 500 pages. Checks run between native calls with a per-call timeout. For a known layout, 4/4 selects the fourth numeric field only in rows containing four numeric tokens. Inspect comparison.jsonl for disagreements. Pass agreement cannot prove correctness. Compare totals only against exhaustive partitions using hospital_resolution.compare or reconcile_sectors. A different hash alone cannot establish independent publication lineage.
* Optional training CSV with name,category enables local centroid suggestions for ambiguous structured headers. Multilingual dictionaries and OCR work without AI services. No remote translation, paid models or uploads. Local transliterations require supplied aliases.

Use **Review hospital identities and spatial evidence** (surveytools:hospital_review) with local JSON. Example using synthetic fields only:

```json
{"sites":[{"uid":"A","iso3":"EGY","provider":"QA","name":"Example","aliases":["مثال"],"issuer":"Example authority","facility_id":"001","site_identifier":true,"admin":"A","lon":30,"lat":30}],"observations":[{"uid":"B","kind":"building","source":"Example","date":"2024","license":"QA","lon":30,"lat":30}]}
```

Use string facility_id or license_number and mark site_identifier true only for an issuer-guaranteed unique site key. Conflicting IDs, divisions, dates, categories, status or spatial spread require review. Names and addresses within 100 m generate review suggestions only. Distances are approximate WGS84 spherical chord distances. Original records are never deleted. The optional counts list needs level (official, verified_registry, mapped, ai_candidate, estimated), iso3, area, year, definition, source and count. The first two require review set to verified by an external reviewer. These are caller declarations, not authentication. The input remains separate from the official ledger.

Normalized observations support hospital_poi, building, imagery and population. Only licensed local points are processed. Spatial matches within 150 m do not prove identity, operation or a missing hospital. [OSM HOT results](mapped.json) use © OpenStreetMap contributors, [ODbL](https://opendatacommons.org/licenses/odbl/1-0/). The point/polygon split exercises indexing on one source, not independent corroboration. HOT extracts include buffered borders. Other imagery, footprint, settlement, registry and POI products require permitted local exports or existing project adapters. No new live integrations with Earth Engine, NASA, Microsoft, Google, Overture, Wikidata, HDX or satellite providers were validated.

## Evidence and reproduction

[Cell-level scores](metrics.json) · [Image-only test](scan.json) · [Streaming benchmark](benchmark.jsonl)

Fixed real PDF references, no random holdout. Egypt pp.30/96/97 used sector by page, standardized governorate label and count (two totals plus 54 values). Tanzania p.29 used names and counts for 31 regions plus three controls, with year supplied separately from the census edition. Burundi p.127 used the national series only. São Tomé and Príncipe p.38 used Table 13. Year and value were scored for the two series. Burundi 2021–23 remain disputed despite correct transcription. A match is an exact multiset intersection after documented name normalization. Incorrect pairs count as both missed and extra. These metrics do not measure automatic year or sector recognition, entity quality or generalization.

|Reading|Matches / returned / expected|Precision|Recall|F1|
|---|---|---:|---:|---:|
|Text|109 / 109 / 109|1.000|1.000|1.000|
|OCR layout 4|41 / 41 / 109|1.000|0.376|0.547|
|OCR layout 6|38 / 38 / 109|1.000|0.349|0.517|
|OCR adaptive|48 / 51 / 109|0.941|0.440|0.600|

Rasterized real pages, not a natural scan sample. In an additional image-only re-encoding of Tanzania the heading became unreadable. Automatic extraction returned no cells. Specifying 4/4 gave 30 matches from 31 readings in layout 4 against 34 controls. Missing entries remain unknown. The [Malaysia table and identity controls](controls.json) include eight synthetic pairs. Two of three intended duplicates merged automatically, with zero incorrect merges. The third lacked a strong key and went to review. No independently labeled real entity-pair corpus was available. Do not interpret review flags as confirmed duplicates.

Run from repository root with PYTHONPATH=. and a local folder containing EGY.pdf, TZA.pdf, BDI.pdf and STP.pdf matching the hashes in metrics.json. Use Tesseract 5.5 with eng, ara, fra and por fast language packs, OMP_THREAD_LIMIT=1. Only the image-only QA conversion uses Pillow. For maps use EGY.zip, BLZ.zip and MYS.zip from mapped.json. URLs can change content.

```sh
python -m unittest discover -v
python qa/phase4c4/hospital_c_controls.py "$DATA/MYS.pdf"
python qa/phase4c4/hospital_c_validation.py "$DATA"
/usr/bin/python3 qa/phase4c4/hospital_c_scan.py "$DATA/TZA.pdf"
/usr/bin/python3 qa/phase4c4/hospital_c_maps.py "$DATA"
for n in 10000 100000 500000; do python qa/phase4c4/hospital_c_bench.py "$n"; done
python scripts/hospital_audit.py "$STATE" "$NEW_DIRECTORY" --offline
python scripts/build_plugin.py dist
```

The matrix includes cached alternatives that may be absent from a clean offline run. Linux Python 3.12 standalone tests passed (286). The packaged QGIS 3.40.6 host passed 99 tests. On Desktop the Ctrl+F focus assertion in test_keyboard_accessibility failed once (98 passed). The same ZIP passed all 99 in a fresh Xvfb profile. Focus timing remains unconfirmed. No test was weakened. Both packaged workflows use frozen826b.py with QGIS Processing on the Python path, Poppler and English Tesseract (including a synthetic image-only layout) for both new algorithms, eight national CSV records, Cairo and Alexandria in synthetic vector containers, and existing regional checks. Run-specific CI results are in PR #49. The benchmark checks every synthetic CSV row including order without writing JSON. Peak RSS is process memory in KiB, one process per size, not a QGIS memory guarantee.

## دليل الاستخدام والنتائج

من أدوات المعالجة اختار **استخراج بيانات المستشفيات للمراجعة**. حدّد الملف المحلي وكود الدولة والمصدر ومجلد جديد. اختار لغة القراءة الضوئية المناسبة، مثل eng+ara، واكتب أرقام الصفحات لو محتاج. لو عنوان العمود مش واضح، راجع الجدول بنفسك قبل اختيار ترتيب العمود وعدد الأعمدة الرقمية. كل قراءة في review.jsonl محتاجة مراجعة حتى لو اتفقت أكتر من محاولة. قارن المجاميع بالتقسيمات الكاملة لنفس السنة والتعريف. النتيجة الفارغة مش صفر.

أداة **مراجعة تكرار المستشفيات والأدلة المكانية** بتفصل الرقم الرسمي والسجل المراجع والخرائط ومقترحات النموذج والتقديرات. تطابق الاسم أو قرب الموقع مش كفاية للدمج. المبنى أو الصورة ما يثبتوش إن المستشفى شغال. الأدوات محلية وما بترفعش ملفاتك لأي خدمة. أدوات قراءة المستندات واللغات لازم تكون متاحة على الجهاز لو هتستخدم المسار ده.

المصفوفة فيها ١٠٠ دولة لها قيمة من أصل ١٩٥. ماليزيا ٣٦٢ حسب فئات الوزارة لسنة ٢٠٢٣، وبليز ١٥ حسب نص تاريخي مفهرس لسنة ٢٠١٠. ده مش معناه إن كل الأرقام حالية أو متساوية في التعريف والجودة. لسه ٩٥ دولة من غير إجمالي مقبول.
