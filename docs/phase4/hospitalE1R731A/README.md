# Hospital E1-R7.3.1-A • QGIS 1.10.1 Experimental

## التشغيل وحدود الاستخدام

في أداة `surveytools:hospital_extract` اختر discover واترك PAGES وCOLUMN فارغين للبحث في المستند بالكامل. حدد لغة التقرير أو استخدم auto مع حزم Tesseract المثبتة محليًا. استخدم geometry لقراءة طبقات النص فقط، وvision لقراءة صورة الصفحة فقط. تحديد الصفحات اختياري. تظل أوضاع الاستخراج الستة السابقة بنفس ترتيبها. اقرأ review.jsonl مع الصفحة الأصلية وتحقق من الموقع والسنة والقطاع. لا تجمع الأعمدة المتداخلة ولا تعتمد أي قراءة تلقائيًا. لا تعني مطابقة الرقم أن تعريف المؤشر وتاريخ الرصد صحيحان.

## Design and safety

* The former full-page OCR test was given a page and internally forced OCR. Linearization loses spatial links between year strips, ownership subrows and adjacent bed series. Small assisted windows improve recognition but require supplied coordinates. The original readers and the [original ledger](../hospitalE1R73/references.json) are unchanged.
* New opt-in discovery scans up to 5,000 pages in 16-page inventory batches. Poppler supplies rotation, word boxes and, with pdfimages installed, an image-area heuristic. Text over a dominant image is reported separately. This cannot authenticate whether a layer was human typeset. Missing pdfimages yields unclassified text layers. No text can mean blank, outlined glyphs or a scan. Images embedded alongside partial text may still be missed.
* Discovery uses existing text wherever possible, then local Tesseract on pages without words or qualifying image-layer misses. It starts with a reduced grayscale render, escalates on hospital clues, and tries quarter-turn correction on rotated misses. Vision forces a new raster read. No reference coordinates, page list, cached readings or answer values enter whole-document discovery. Offline only. Missing tools or invalid geometry raise errors. Cancellation is cooperative between subprocesses.
* The page diagnostic records table, chart, prose, whitespace and panel signals. These are heuristics, not chart recognition or a complete cell grid. Word baselines and gaps locate count strips, ownership subrows, stacked headings, adjacent columns and separate panels without requiring visible ruling. Lines, shading and merged spans are not explicitly segmented. Tables near each other may share a row envelope. A carry requires the next consecutive page with compatible numeric width and alignment. Repeated headings reset anchors. Footnotes and conflicting units suppress some candidates.
* Boxes are [left, top, right, bottom] in displayed page coordinates normalized to 10,000 on each axis after undoing recognition rotation. They enclose evidence tokens and inferred row or table spans, not borders. Display crops use the same page origin, with pixel bounds scaled independently on each axis. No arbitrary skew or displaced crop registration is claimed.
* Arabic visual-order tokens and Unicode digits, English, French and Portuguese cues are handled in hospital_semantics.py. Read raw_year, detected_calendar, year_basis and publication_date_label separately. An explicit Hijri year stays Hijri. Unmarked 14xx dates, fiscal years and ranges retain the expression without a converted observation year. Do not interpret an unknown year as the current year. Scope and ownership labels are hypotheses. Duplicate or inconsistent readings can be flagged locally, never summed. Nothing updates official statistics.

## Failure analysis by publication

|Publication|Failure mechanism and remaining risk|
|---|---|
|Saudi GASTAT|A narrative count with a separate date requires statement context, not a regional row.|
|Saudi history|Visual-order Arabic headings over neighbouring bed and hospital columns with Hijri markers. OCR alone misses the series.|
|Jordan recent|Year strip beside bilingual text. Raster reading can lose dates even with readable counts.|
|Jordan ESCWA|Rotated CCITT scan with a searchable layer. The government row inherits the hospital label. Its ten matches use existing text, not new OCR.|
|Oman|Adjacent indicators in a bilingual panel. Geometry retains horizontal association.|
|Morocco|Public-sector time series already readable. Preserve heading and repeated numeric values in different years.|
|Tunisia|Vertical hospital subtypes interleaved with other institutions. A neighbouring specialized column must not classify every hospital.|
|Algeria A4|Inline EPH abbreviation and wrapped private count. Neither observation year is safely linked.|
|Algeria A3|Outlined glyphs, no usable text. A wrapped French statement needs raster recognition. Its reference year is unknown.|

## Reproduction

Use local copies matching the nine manifest hashes, Poppler and Tesseract with the listed languages. Run each document in a fresh process on Linux. Set INPUT to the international PDFs, RUN to disposable output and PYTHONPATH to the extracted package root. Run international_r73.py against cfc1633 first, switching to this build for subsequent commands.

```sh
mkdir -p "$RUN/measured"
cp docs/phase4/hospitalE1R73/references.json "$RUN/"
python qa/phase4c4/international_r73.py "$INPUT" "$RUN/references.json"
for mode in geometry vision discover; do
  for i in 0 1 2 3 4 5 6 7 8; do
    python qa/phase4c4/detection_r731.py "$INPUT" "$RUN/references.json" "$RUN/measured" "$mode" "$i" || exit 1
  done
done
python qa/phase4c4/report_r731.py "$RUN/international.json" "$RUN/measured" "$RUN"
```

With QGIS Python, repeat detection_r731.py using registered for each index 0 through 8 and separate output directories. Append both directories to the report_r731.py command to include the registered comparisons. For the 109-cell control follow [R7.3](../hospitalE1R73/README.md) with processing and run score_r72.py INPUT_RESULTS OUTPUT_DIR processing. No PDF is redistributed.

## Interpretation

[Summary](summary.csv) and [cell evidence](results.json) include the independent baseline rerun. Full and vision use a preselected reference **page** with no coordinate hints, assisted also gets coordinates. Geometry and discover inspect all pages. Document languages are supplied in all five comparisons. Only after extraction, bin numeric cell centers by annotated window and require equal width and ordered equality for credit. On the rotated page use increasing display y for reading x after a counterclockwise turn. No matching by answer value. Scoring tests numbers in place, not semantic correctness. The dated subset additionally requires exact numeric year. Non-labelled candidates are neither scored nor assumed correct. Timings sum process wall times under concurrent load, not interactive latency. RSS columns give separate maxima for the Python process and a child, not combined peak memory. These nine documents were inspected during development and are no longer an independent holdout.

## Results and limitations

* Reproduced cfc1633 with 10/44 full-page OCR and 36/44 assisted. Fresh vision matched 16/44 (F1 0.5333), including 10 with matching dates. None of the 7 additional unlabelled vision candidates is scored. No claim of equivalent recall on arbitrary scans.
* Geometry matched 43/44. Whole-document discovery inspected 1,774 pages without a page or column hint. It found 44/44 numbers in their annotated windows, 41 with the reference year. Thirty came from presumed native text, thirteen from text on image-dominated pages (Oman and historical Jordan), one from new raster OCR (Algeria). Two Algerian dates are missing in the extraction, another has no reference year. The 71 additional candidates on labelled pages and 732 on other pages are unscored. In particular the 627 additional Saudi candidates need independent review. Neither precision outside the labelled windows nor national totals can be inferred.
* Total standalone extraction seconds were 678.378 for discovery, 163.117 for geometry and 102.493 for nine selected vision pages. Maximum discovery RSS was 40,940 KiB for the parent and 247,424 KiB for a child. Large publications and pages without text remain expensive.
* [Original rerun](baseline340.csv), [3.40.6](q340/metrics.csv) and [3.44.16](q344/metrics.csv) all match 107/109 using 25 fresh Tesseract calls per run. Unresolved Egyptian government locations are Red Sea and Matrouh. Separate R7.3 profile replays on [3.40.6](q340warm/metrics.csv) and [3.44.16](q344warm/metrics.csv) match 107/109 using zero calls. An initial 3.40.6 warm check under a different HOME correctly failed the no-call assertion. Use the same populated disposable profile for cold and warm runs. No replay is counted as new OCR.
* [Local package checks](local.txt) include real registered synthetic mixed-page tests, Linux QGIS Desktop 3.40.6 and separate standalone tests. The 3.44.16 host was isolated Ubuntu 24.04 PyQGIS. International PDFs were local hash-checked copies. Poppler and Tesseract are external executables. The runner supplying 3.44.16 first used the unclassified text-layer path without pdfimages for documents 0–3, then included pdfimages for documents 4–8. Compare values and dates separately from source tags.
* Recommended follow-up is an independently annotated unseen set including negative pages, more precise column spans for mixed-language scans, and separate scoring for ownership, year, row labels and false proposals per document. No follow-up stage is included.

تم العثور على الأرقام المرجعية الـ44 في أماكنها، لكن 41 فقط طابقت سنة الرصد أيضًا. ساهم نص ملفات PDF في 43 خانة، والقراءة الضوئية الجديدة في خانة واحدة. القراءة من الصور وحدها أصابت 16 من 44. يوجد 803 مرشحين خارج التقييم، ولذلك لا يمكن تعميم الدقة أو اعتماد الإحصاءات دون مراجعة.

The packaged surveytools:hospital_extract algorithm ran discover with blank PAGES on all nine PDFs on each host. All 18 comparisons matched standalone values and years in the labelled windows. Each host returned 44 numeric matches, 41 dated matches and 803 unlabelled proposals. See the registered rows of summary.csv and same_labelled_values_and_years in results.json. The elapsed times are not isolated speed comparisons.
