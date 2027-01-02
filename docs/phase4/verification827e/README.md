# F8.2.7-E · Experimental

في «تصنيف المنشآت ومطابقة المصادر» راجع نوع الاقتراح وسببه. في «فحص مواقع المنشآت ببيانات الأقمار الصناعية» فعّل صور Sentinel-2 لمجموعة محلية صغيرة. افتح ملف GeoTIFF المشار إليه في حقل rgb_file فوق طبقة النقاط. قارن تاريخ المشهد والموقع بسجل المنشأة. لا تثبت الصورة وظيفة المبنى أو استمرار تشغيله. راجع official_watch.csv بعد تفعيل اكتشاف المصادر في تدقيق الدول.

## Names

The same Processing tool now combines multilingual terms, class-specific words learned from at least five distinct names with 90% agreement, and a more conservative centroid fallback. The model preserves Indic marks while folding Latin accents and Arabic diacritics. Conflicting cues lead to abstention. At least two eligible classes are still required. The basis field distinguishes the decision method. A negative cosine margin can occur when term evidence overrides weak centroid evidence. These scores are uncalibrated. No suggestion authorizes a merge or official count.

Use qa/phase4c4/evaluate827d.py with the packaged provider. Test groups retain the D split and exclude both old and new equivalent name keys from training. validation.json uses the retained rows from the D snapshots. D results informed development. The ET03 regional check is separate.

| Evaluation | Test rows | Suggested | Agree | Agreement among suggestions |
|---|---:|---:|---:|---:|
| Five development countries D | 17002 | 12011 | 11443 | 95.27% |
| Five development countries E | 17002 | 14573 | 14364 | 98.57% |
| Additional countries D | 24827 | 9937 | 9794 | 98.56% |
| Additional countries E | 24827 | 12357 | 12007 | 97.17% |

external.json compares the two classifiers on additional Kenya and France health extracts and Peru education data from HOT (© OpenStreetMap contributors, ODbL). Use facility_sources.osm_sites on the recorded extracts, then evaluate with each model on the same grouped split within each country. Each model fits local training rows. These are not zero-shot tests. Wider coverage also produced more mismatches in this cohort. Existing labels are imperfect and class frequencies are uneven.

## Optical review

Set OPTICAL=true in surveytools:facility_satellite to request additional Sentinel-2 L2A imagery independently of the existing WorldCover and Earth Engine settings. This option sends one 0.1° bounding cell to Earth Search and uses public AWS assets. Limit each batch to 500 points within one such cell. Up to two scenes are tried in order of scene cloud percentage from the first 30 results. This can download hundreds of MiB per scene (420 MiB limit per file). Use OFFLINE to replay valid cache entries. Local results include sensitive locations.

Only a clear center and at least 80% eligible pixels in the 51×51 scene classification window (20 m grid, classes 4–6) qualify. Each output covers 101×101 pixels on the native 10 m RGB grid. A missing chip stays null. Scenes can differ in date. The filter is a proxy for visibility. Inspect chips manually. Satellite observations never change the declared facility type.

Local packaged QGIS 3.40.6 used downloaded Copernicus scenes through the offline cache on retained education points. Alexandria had 85/85 eligible. Colombo had 336/381 on the first scene. The second scene recovered 45/45 remaining points. All 466 RGB files passed band, size and pixel-spacing checks. optical.json stores scene identities and digests without site coordinates. CI uses synthetic cloud and clear tiles to test both QGIS versions without a large optical download.

## Official discovery

Use country_coverage with DISCOVERY enabled to produce official_watch.csv. Full statistics refresh also writes official-watch.json in the profile. With a missing catalogue or configured series, a separate official-watch-partial.json preserves the previous full report. The optional scheduler requires QGIS to be running. The UNSD directory is compared with reviewed references and new candidate links are not followed. WHO and UIS definition changes are listed for review. A UIS failure triggers a bounded query for the same indicator through the current year. The ledger still validates series, units and dates.

The 195-country snapshot includes 167 exact directory matches, 7 link differences, 16 static offices and 5 contextual references. A link is not an automated national data feed. coverage.csv records the latest available values, years and flags for eight indicators. At least one is present for 189 countries. The five new UIS series contribute 700 latest observations on primary school computers, basic drinking water, handwashing, single-sex sanitation and disability-adapted infrastructure and materials. All eight series yielded 7,730 historical observations including latest values. Blank means unknown. Neither percentages nor historical WHO density supply national hospital or school totals. See sources.json and catalogues.json for provenance.
