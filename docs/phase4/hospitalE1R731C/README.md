# Hospital E1-R7.3.1-C · v1.10.1 Experimental

## التشغيل وحدود الثقة

اختر adaptive في أداة الاستخراج للحصول على مرشحات للمراجعة. التثبيت العادي لا ينزّل نماذج. المعالجة المحلية تعمل دون اتصال عند توفر الأدوات وحزم اللغات. لا تُنقل النتائج إلى الأرقام الرسمية. راجع صورة الخلية والعنوان والسنة والتعريف والتقسيم الجغرافي قبل الاعتماد. اختيار القالب يتطلب رابط الناشر المطابق ورمز الدولة. الجدولة اختيارية من خارج QGIS، وتوقّف بإلغاء مهمة المجدول. احتفظ بنسخة من المصادر وسجل المراجعات. الحد بالميجابايت يخص نقاط الحفظ المضغوطة فقط.

## Execution and trust boundary

- Use Processing OCR option 12 (adaptive), or extract_file(path, iso3=..., source=..., ocr="adaptive", cache_dir=..., diagnostic=events.append, check=cancel_check). Existing indices and defaults retained. Configure adaptive_options with integer max_mb (256), max_model_pages (4), timeout (100 seconds for worker), seconds (1800 cooperative document limit). Zero MB disables checkpoint use, zero model pages disables inference. Native discovery precedes raster recovery. English line cleaning, grouped counts, enlarged strips and dated enumeration precede local model escalation on table, rotation or hospital evidence. Date context uses alternate rendering and layout passes. Missing local worker does not require installation. Worker failure falls back to discovery. A hard timeout or interruption can require rerunning with the same cache. Native tools may delay cancellation. Diagnostics include page decisions, fallbacks and cache events. No remotely hosted inference.
- [Reviewed structure](../../../survey_tools/hospital_templates.py) reproduces from the 2023 Jordan in Figures edition. Only registered publisher URL family and ISO are eligible. Match title, reviewed aliases, aligned count cells, explicit Gregorian strip and unique table. Recompute normalized geometry. An incompatible or missing table returns to ordinary discovery. Local reviewers can learn a structure from inventory words, append it under kind template and family name in hospital_state and pass registry (directory) and profile (verified metadata). Review history integrity is checked, local reviewer identity is trusted, not authenticated. Provide updated definition, calendar, unit, publisher, family, boundary and language via profile. Without that metadata the registered context is assumed. A change only described elsewhere in prose or administrative law can escape detection. No autonomous registration or statistical approval.
- Run python scripts/hospital_refresh.py STATE --publications docs/phase4/hospitalE1R731C/subscriptions.json --online --due in an explicitly enabled cron or Task Scheduler job. QGIS can be closed. Omit --online for cached sources, omit --due to force check. No new scheduler enabled. Use stable names, approved public HTTPS PDF or CSV URLs in preference order, and optional complete regions. New edition URLs require explicit registration. Changed content on the same URL is detected by SHA. Existing conditional cache, host controls and Hospital D intervals apply. Inspect publication events via hospital_state.history(STATE/publications, "health" or "review", name). rollback(folder, kind, name, id) appends a restored snapshot, leaving history intact. Archive original PDFs separately. Live [checks](checks.jsonl) show download, revalidation, offline hit, revalidation after offline and due skip. [Queue](queue.json) includes five readings outside the matched table, quarantined. Offline access can trigger an extra due revalidation. Failures do not replace official records.
- SQLite quota across adaptive checkpoints in a shared folder counts compressed payloads, not file high-water mark, other modes, model weights, independent source caches or evidence. A transaction evicts oldest entries. Active readers use detached bytes, concurrent misses can duplicate work. usage and trim report or shrink payloads. Full database damage may require a new disposable cache. Do not delete evidence.sqlite. Identity includes input, page, settings, engine environment and worker/model configuration. Review flags cover missing evidence, invalid counts, period, unit, geography, same-key duplicates, changes over 50% of prior magnitude (floor one) and complete comparable region sets. These are alerts only. Changed years are separate series keys, not proof of comparable cohorts.

## Evidence and limits

[Summary](results.csv) uses the B windows and scoring. Only labelled cells contribute to TP/FP/FN. Numeric agreement is weaker than geographic, semantic or publication accuracy. No fresh holdout was opened. The old 24-cell set is now development data.

|Run|Numeric|Including period|Outside windows|Seconds|
|---|---:|---:|---:|---:|
|Original documents, intelligent (native allowed)|44/44|42|792|658.178|
|B image strategy replay|44/44|27|69|210.724|
|C adaptive images|44/44|42|69|183.413|
|Former holdout, C without worker|23/24|23|8|34.246|
|Former holdout, C worker available|23/24|23|8|32.750|

- Saudi Arabia 13/13, Jordan 13/13, Oman 3/3, Morocco 9/9, Tunisia 3/3, Algeria 3/3 numerically. Algeria still has two unresolved periods. Worker documents fell from nine to six. CPU seconds 205.226 to 167.988. Peak child RSS 864096 to 834920 KiB, parent 36300 to 71828 KiB. Single passes under varying load, separate RSS peaks, no guaranteed speedup. See [previous comparison](../hospitalE1R731B/summary.csv).
- Prior 4/24 included four Jordanian cells. Broken grouped hospital/bed headings, damaged time-series strips and dated prose accounted for remaining misses. Repaired Jordan 13/13 and 8/8, Mauritius 2/3. One reading (5) outside original x window remains a miss. Scoped precision 100%, recall 95.83%, F1 97.87%. Eight outside predictions unjudged. Zero worker calls on this set in either C run. English prose rule needs explicit place, year and enumerated hospital subtype. Arbitrary multilingual narratives, fiscal conversions and generalization remain unresolved.
- [682 prior review entries](review.jsonl) retained. 557 period hints, 8 bed contexts, 2 competing subcolumns, 50 unresolved place/sector and 65 insufficient context. A hint does not establish a year. No automatic acceptance.
- [Successive editions](editions.jsonl) trained on 2023 p40, reused on both subsequent filenames p54 and p46 with 3 cells each and matching shared years. Filename year is not assumed to be publication year. No false selection observed in these two positive examples. Synthetic rejection tests are not an international false-match estimate.
- [Full Saudi](whole/SAU.json) and [Omani](whole/OMN.json) documents rasterized in full with empty text confirmed. No page, language or cell hints. Both target pages discovered (1/1 and 2/2 respectively), 4/4 labelled values. Cold/warm 10.972/0.302 and 112.919/0.138 s with equal readings. Only three pages total, not a large-book raster test. The other image tests use selected pages.
- [QGIS 3.40.6](q340/registered.txt) and [3.44.16](q344/registered.txt), packaged Linux Processing, original mode 107/109 each, two Egyptian geographic misses, byte-identical cells.csv. Adaptive smoke on two stripped documents per version without/with local worker. [Validation](validation.txt) includes Python 3.12, 99 Linux 3.40.6 integration tests, Desktop and Bandit. Bandit low findings remain, an existing import ordering warning in hospital_algorithm.py remains. Optional Windows inference unverified.

## Replay

Follow [B setup](../hospitalE1R731B/README.md) including local worker, pinned models, source hashes, raster and manifest generation. Set PYTHONPATH to repo root or extracted ZIP. Use a fresh process per index with OMP_THREAD_LIMIT=1.

```sh
Q=qa/phase4c4
mkdir -p "$OUT"/{whole,orig,pix,adpix,adhold,light}
D=docs/phase4/hospitalE1R731C
R=docs/phase4/hospitalE1R73/references.json
python "$Q/editions_r731c.py" Jorinfo_2023.pdf Jorinfo_2024.pdf Jorinfo_2025.pdf
python "$Q/whole_r731c.py" "$DEV_PDFS" "$R" "$OUT/whole"
python "$Q/review_r731c.py" "$DEV_PDFS" docs/phase4/hospitalE1R731B "$OUT/review.jsonl"
for i in 0 1 2 3 4 5 6 7 8; do
 python "$Q/intel_r731b.py" "$DEV_PDFS" "$R" "$OUT/orig" intelligent "$i"
 python "$Q/intel_r731b.py" "$DEV" "$DEV/manifest.json" "$OUT/pix" ai_pixels "$i"
 python "$Q/intel_r731b.py" "$DEV" "$DEV/manifest.json" "$OUT/adpix" adaptive "$i"
done
for i in 0 1 2; do
 python "$Q/intel_r731b.py" "$TEST" "$TEST/manifest.json" "$OUT/adhold" adaptive "$i"
 env -u SURVEY_DOCUMENT_PYTHON python "$Q/intel_r731b.py" "$TEST" "$TEST/manifest.json" "$OUT/light" adaptive "$i"
done
python "$Q/results_r731c.py" "$OUT"
python -m unittest discover -v
python scripts/build_plugin.py "$OUT"
```

For original Processing run measure_r72.py ROOT ISO processing OUTPUT for EGY TZA BDI STP under each QGIS Python then score_r72.py RECORDS OUTPUT processing. Run model_r731b.py on stripped PDFs with the manifest and trailing arguments local adaptive for 0.pdf and adaptive for 8.pdf. Synthetic tests in test_hospital_adaptive.py cover drift, ambiguity, failures including simulated ENOSPC and timeout, concurrent access, interrupted transaction, rollback and recovery. They do not demonstrate live outage rates.
