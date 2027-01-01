# Hospital E1-R7.3.1-D | Frozen external validation

**Failed independent acceptance.** Keep the plugin experimental. The nine familiar publications do not predict extraction on new publications. No model, template, prompt, production code, statistical store or plugin ZIP was changed. All outputs are review material.

**النتيجة المستقلة** لم يستخرج المحرك أي خلية مكتملة من ١٨٦ خلية في ست دول جديدة. تطابق أرقام صور التطوير لا يضمن صحة المكان أو السنة أو نوع المنشأة. لا تعتمد أي مرشح تلقائيًا، ولا تجمع القطاعين إذا اختلفت الفترة أو التغطية.

## Scope and separation

[Freeze](freeze.txt) pins db0f7a7fce157a33e0c48642627b2305316acb64 and the package. [Runtime](environment.txt), [worker](worker.txt), [blind input identifiers](blind.json), [primary links](urls), [publisher and definition](corpus.tsv), [references](labels.tsv) and [prediction adjudication](adjudication.tsv). SHA checks precede execution. No known URL/hash overlap with earlier evaluation manifests. This establishes project-level separation only. Retain B's reserve. Do not reuse these publications for another independent claim after tuning.

Each count in a reference row is one cell, in slash-delimited scope order. Pages are PDF ordinals. Labels were transcribed against the source and reviewed separately from inference, without a second human annotator. Retrieval dates and PDF metadata are not observation dates. No guessed zeros or retroactive edition alignment. Primary checks:

* India, 110. Government annex pp.4–5 explicitly provisional, dates vary by row. Exclude NA and NIL. Second visual check corrected transcription of Tripura to 104/53/157 with no prediction on either annex page of the original. Retain Rajasthan 2170 + 867 vs printed 3036 and summed state totals 60620 vs 60621. No recomputation of official data. Panel participation on p.2 is a different universe.
* Spain, 57. 18 regional rows plus published totals. 471 + 283 = 754. Cross-check dependencies and region sums. Andalucía in 2022 p.86 differs from 2023 p.91.
* Japan, 6. Components sum to 8122 and 8156. 2022 agrees with earlier table p.1. Germany, 10. Bavaria only, 2023 count 352 agrees with earlier p.9.
* Australia, 2. 693 public and 657 private from different fiscal years. Ireland, 1. HIPE coverage from a government-hosted ESRI study, not a national facility census. Source read only for both.
* Mexico INEGI negative control only. Private inpatient establishments and rounded shares cannot establish a hospital count. No outputs, excluded from positive denominators. [Other attempts](blocked-urls.txt) returned HTML instead of a federal PDF (DEU) and HTTP 503 (POL).

## Findings by severity

1. **High, scope and retrieval.** For the six new originals, native geometry and registered adaptive both with and without the worker returned no candidate on any labelled page. Nine unrelated predictions (contents, footnote, hospital model codes, publication day) were inspected individually. Micro TP/FP/FN 0/9/186, precision/recall/F1 zero. Macro recall and F1 zero across six, macro precision zero over two defined denominators. All six need assistance. Linked numeric, area, date and indicator hits each 0/186, including 0/3 all-sector national totals (Japan twice and Spain). Even removing India leaves 0/76. This is an assessment of these documents, not a country population estimate. Observed false positives are not nine confirmed bad official records.
2. **High, mixed PDFs and numeric meaning.** India original returned no fields despite the image annex. On [whole-document rasters](scans.csv), lightweight hit 2/4 labelled pages among 5 pages emitting records, AI 3/4 among 6. This proxies discovery by output, not internal page visits. The 5-page India and 27-page Australia inputs are raster conversions, not 32 scanner originals. India contains genuine image material. No page/value/year triple matched out of 112 on either path. At most nine matched page and number alone. Bed columns yielded e.g. 3086 and 145255 as counts and 2040 and 1915 as dates. Australia AI found page 3 but read 5. Do not infer valid cells from page hits.
3. **High, regression risk between modes.** The [original](q340/metrics.csv) 107/109 uses known pages, languages and enhanced Processing. 109 numeric, 88/90 geographical, 22/22 national, two Egyptian assignments missed, 32 Burundi extras. [Second host](q344/metrics.csv) same. Adaptive on isolated text-stripped historical pages [only 27/109 or 37/109](legacy-images.csv) without/with worker. Different inputs and route, not a reproduction of the enhanced score.
4. **Medium, generalization and cost.** Development [stripped images](documents.csv) 13/44 (11 dated) without worker, 44/44 (42 dated) with worker. Saudi 1→13, Jordan 0→13, Oman 0→3, Morocco 9→9, Tunisia 0→3, Algeria 3→3 with two missing periods. Previously tuned set 23/24 in both routes, missing one Mauritius cell. The fresh six cost 30.875→65.016 seconds on 3.40 and 31.238→60.543 on 3.44 without any accuracy gain. Keep AI optional. Model availability is not proof of invocation. [Instrumented direct replays](profile.csv) count actual calls, including zero warm inferences. Cache sizes are cumulative. Elapsed and CPU seconds, Linux RSS KiB (parent and largest child maxima, not simultaneous allocations), concurrent workloads, single passes, no speed guarantee.
5. **Medium, review and measurement.** [69 extra image predictions](outside.csv) comprise 58 numerically consistent, nine lacking sector, one ambiguous and one numeric mismatch. This set need not be identical to earlier extractions of equal size. [Purposive replay sample](sample.csv) from six pages of the earlier 792-outside task, 191 rows, no random extrapolation. Moroccan p.172 hospital column includes Tanger 24, Oriental 20, Fès 21 without year. Jordan p.185 and Tunisian p.89 contain additional series requiring scope checks. Saudi p.115 includes 72 and 74 with Hijri periods, p.140 includes unrelated physicians (3699), p.144 has grouped undated series (Riyadh 27/26/24). Similar values alone do not prove duplicates. Unresolved geography, dates and duplicates stay unverified. No global precision claim.

## Interpretation and recovery

[Micro and per-document macro](summary.csv) grouped by corpus, version, route, country and language. Blanks denote undefined. Historical windows use the existing ordered one-to-one protocol **after** inference. These matches establish numeric location, not correct attribution in every emitted field. Dated counts additionally require matching periods. Outside-window rows excluded from historical scoped precision remain reviewable. Duplicates in adaptive summaries count repeated boxes. Manual indicates need for review or missing fields, not intervention during extraction. Failed Processing calls retain error tails and null version under the launching host folder. Empty outputs stay in recall denominators. No proof of zero silent loss.

[Jordan](jordan.jsonl) is the sole verified family, with reuse across 2023–25. [Earlier editions](past) and current Japan, Bavaria, Spain and Mexico have zero eligible templates by publisher/ISO. This is a negative test only. No three-publisher positive generalization claim. Seven synthetic incompatible metadata cases rejected. [Replay](verify.txt) checks saved ledger equality (100 values in 195, including 31 official national and four official derived), not live availability. All observed candidates required review, zero promotions observed.

[Recovery events](recovery.json) include real Jordan download, not-due check, conditional revalidation and offline access. Simulated network loss retained the same hash but refresh failed. No unattended scheduler soak. After actual child termination and deliberate checkpoint corruption the repeated synthetic two-page fixture returned both readings. Simulated ENOSPC allowed extraction without durable cache guarantees. Worker timeout gave only 2/3 Jordan readings, retry 3/3. Synthetic revision/rollback tests in test_hospital_evaluation.py. Technical recovery alone is insufficient. Require semantic and coverage checks before changing defaults, broadening scope or merging.

### Protocol comparison and second outside audit

[Comparison](comparison.csv) repeats R73 selected-page automatic OCR 10/44 with 69 outside, assisted 36/44 plus 9 FP, full native geometry 43/44 (42 dated, 756 outside), full intelligent automatic 44/44 (42 dated, 792 outside). Full intelligent direct execution took 1097.499 s, including two documents consuming 990 s together. Registered full geometry reproduced 43/44 on both. Full intelligent is a separate direct run, not registered adaptive. The six positive new originals and the 44-cell development rasters are separate full-input adaptive tests. Do not add the counts.

The earlier 69 are **different** from the 69 adaptive image extras. See [prior](prior) readings. All seven Jordan extras are workforce (physicians, dentists, pharmacists, nurses, associates, assistants, midwives). Morocco p.171 has eight hospital activity numbers from table 4.2 and one missing value, outside the facility series. Algeria p.20 has ten extras including beds 72558, day establishments 246, year references, physician ratio denominator 1209 and unparsed values. Saudi p.1 has 43 chart/prose collisions including female nurses 179177, dentists 19598 and dates. Retain unclear region numbers as ambiguous. This is not an exhaustive validation of all Saudi chart labels.

## Reproduction

Use Linux, isolated fresh profiles and the extracted ZIP first on PYTHONPATH. See [validation](validation.txt) and [first Desktop failure](desktop-first.txt). The OpenAI Sans vs DejaVu Sans system defaults differed. Inputs and OCR pack hashes were controlled, not all system fonts. No Windows Desktop claim. Acquire publisher PDFs via urls and past. Place the SHA-checked originals in input as KEY.pdf with blind.json. For the historical cohorts use hospitalE1R73/references.json, hospitalE1R731B/{pix,hold}/manifest.json and measure_r72.CASES with the named source PDFs. Generate image inputs with raster_r731b.py, legacy_r731d.py and scan_r731d.py. Never substitute a changed PDF. Run one process per input. No training or model downloads during evaluation.

```sh
D=docs/phase4/hospitalE1R731D
Q=qa/phase4c4
export OMP_THREAD_LIMIT=1 QT_QPA_PLATFORM=offscreen
# Set TESSDATA_PREFIX to matching packs. Unset SURVEY_DOCUMENT_PYTHON for light.
# For ai set it to the isolated worker interpreter in worker.txt.
mkdir -p replay
python "$Q/run_r731d.py" input IND replay adaptive
python "$Q/run_r731d.py" input dev0 replay geometry
python "$Q/profile_r731d.py" input pix0 disposable-cache
python "$Q/recovery_r731d.py" "$B/pix" docs/phase4/hospitalE1R731C/subscriptions.json
# Score saved predictions. B contains pix/ and hold/ PDFs. R contains R73 originals.
python "$Q/score_r731d.py" "$D" "$B"
python "$Q/scoring_scans_r731d.py" "$D"
python "$Q/comparison_r731d.py" "$D" "$R"
python "$Q/verify_r731d.py"
```

The offline scorers substitute saved predictions for inference and verify source hashes. Fresh scoring asserts the actual adjudicated prediction multiset and disjoint pages, scan scoring checks for any potentially valid dated match. Both deliberately stop for new adjudication when that evidence changes. No results are passed back into production. Errors are retained. Timings include Processing initialization and automatic localization, exclude download and generation of test rasters. Repeat cache measurements refer to extraction cache, not OS cache. Raw outputs are for QA only, not source republication or a verified hospital dataset.
