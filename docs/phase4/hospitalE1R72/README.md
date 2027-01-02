# Hospital E1-R7.2 — Multilingual OCR audit

Survey Tools 1.10.1 Experimental. The old package is [R7.1](../hospitalE1R71/README.md) at c9e3785d7d1b7ceef5345a0789f3608573fd8951. No changes to national figures, historical observations or the official validation gate. These are review candidates only.

## Fixed corpus and scoring

* [EGY](https://www.capmas.gov.eg:8080/Publication/Pdf/fe3d253e-f2bd-4333-ab12-c041bad1738c.pdf), CAPMAS 2024, PDF pages 30, 96, 97. Two panels of 27 regions and one national total each. The R7.1 package reproduced 22 government and 21 private matches. The improved output matched 26 government and 28 private cells. Both published totals were read directly. North and South Sinai were resolved independently from full labels. Matching the same government number for both does not distinguish them, so check the raw labels in cells.csv.
* [TZA](https://www.nbs.go.tz/uploads/statistics/documents/sw-1720088450-2022%20PHC%20Initial%20Results%20-%20English.pdf), NBS page 29 Table 6. The column called Hospital is beside Health Centre. Shaded headings can disappear on ordinary OCR passes. A contrast pass recovers the heading. A name-only vocabulary from the publication supplies geographic spellings. Mainland and Zanzibar are subtotals and never added back to regional counts. The table alone does not supply an observation year to the engine.
* [BDI](https://www.insbu.bi/documents/Annuaires/Annuaire_Statistique_Burundi_Edition_2023.pdf), INSBU page 127. The labelled series is the 11 national observations from 2013–2023. All separate public, private and faith-sector readings are retained as unlabelled for scoring. Their accuracy is unknown. The old unrelated table readings without sector labels remain false positives.
* [STP](https://minsaude.st/wp-content/uploads/2023/08/Anuario-de-SAUDE-STP-2022.pdf), Ministry of Health page 38. Eight printed annual hospital counts. Repeated numbers require distinct year assignments.

The benchmark represents the development corpus, not a held-out study or a worldwide accuracy estimate. Only recognition runs before scoring. Ground-truth numbers never select a pass. The rank considers readable aligned cells, an explicit total, and confidence. The optional image backend still gets a raw pass because binarization alone lost a government panel and the Burundi table in a development run.

[Metrics CSV](metrics.csv) · [JSON](metrics.json) · [Cell-level evidence](cells.csv) · [R7.1 baseline](r71/metrics.csv) · [Optional OpenCV](opencv/metrics.csv)

The scorer consumes a multiset of fixed keys once. Egypt uses panel by source page, normalized full name and count. Tanzania uses area and count. The time series use year and count. R7.1 aliases are unchanged. An unresolved reference row counts as an FP and its unmatched reference as an FN. Precision = TP / (TP + FP), recall = TP / (TP + FN), F1 = 2TP / (2TP + FP + FN). Empty precision is undefined. The numeric diagnostic matches the multiset of exact numbers within a panel ignoring location/year. It is **not** cell accuracy. Geography compares location keys including total labels in the two geographic tables, ignoring numbers. National accuracy includes 19 time-series totals plus three national panel totals. Duplicate count means extra predictions with an identical full key. Unlike the old benchmark, no OCR is filtered out by a mismatched method prefix.

## Exceptions and controls

CAPMAS page 30 prints Red Sea beside مطروح and Matrouh beside البحر الأحمر. The conflict also appears in the native text layer. Both OCR cells are quarantined with the two label readings, counted as misses against the existing English-keyed reference and excluded from automatic reconciliation. The original statistical ledger has not been revised. The government total of 677 stands on its printed row. The 27 private regions on pages 96–97 sum to the printed 1,153. Never use those totals to fill missing cells.

The production run had 141 rows including 32 additional unlabelled sector readings. The scorer checks ordered identities across direct extraction, production, and registered QGIS before aggregation. No silent loss was observed at these boundaries. This cannot detect all missing tokens before reconstruction. An early development bug consumed the consolidation generator before export. The fix materializes it once and the benchmark rejects empty enhanced outputs. Same-scope duplicates in a numbered table keep repeated evidence. Conflicting counts require review. Multi-page reconciliation needs compatible identifiers, year, definition and a complete known partition. The implementation does not infer arbitrary headerless continuations, and multi-line support is bounded to an adjacent label line. Unknown names, mixed definitions and tiny or merged cells can still require review. Numeric column guesses based on count magnitude have been removed.

## Replay on Linux

Use the exact input hashes in metrics.json and filenames EGY.pdf, TZA.pdf, BDI.pdf, STP.pdf. The documents are not bundled. The runner works offline. Our main run used Python 3.12, Poppler 26.05.0, Tesseract 5.5.0 with eng, ara, fra and por, no optional OpenCV. For the optional variant add the isolated OpenCV headless 5.1.0.95, NumPy and Pillow environment only to the production subprocess. The old-package comparison uses engine mode alone. The scorer accepts a trailing list of modes for these subsets.

    ROOT=$PWD
    export OMP_THREAD_LIMIT=1 QT_QPA_PLATFORM=offscreen
    work=$(mktemp -d)
    python scripts/build_plugin.py "$work"
    cmp dist/survey_tools-1.10.1.zip "$work/survey_tools-1.10.1.zip"
    unzip -q "$work/survey_tools-1.10.1.zip" -d "$work/pkg"
    export PYTHONPATH="$work/pkg:/usr/share/qgis/python/plugins"
    mkdir "$work/raw"
    for iso in EGY TZA BDI STP; do
      for mode in native 4 6 adaptive engine production processing; do
        py=python
        if [ "$mode" = processing ]; then py=/usr/bin/python3; fi
        "$py" qa/phase4c4/measure_r72.py "$PDF_DIR" "$iso" "$mode" "$work/raw/$iso-$mode.json" || exit 1
      done
    done
    python qa/phase4c4/score_r72.py "$work/raw" "$work/report"

Mode 4 and 6 are isolated legacy recognition passes. Adaptive uses legacy thresholding method 2. Engine and production are distinct calls. Processing also includes initializing and shutting down a QGIS application. All OCR measurements reject any pdftotext invocation. Times are single wall-clock observations, summed over country processes which ran concurrently under varying CPU load. RSS fields are the highest per-process and child peak KiB from Linux getrusage, not simultaneous whole-system memory. Reproduce functionality rather than timings. The real four-document host run used Linux QGIS 3.40.6. Both CI versions use a synthetic image-only table to avoid external downloads.

## ملخص عربي

القياس بيقارن كل خلية مرة واحدة. النتيجة على التقارير الأربعة تخص العينة دي فقط. تم فصل المستشفيات عن الأسرة والمستوصفات، وفصل اتجاهات أسماء المحافظات. تعارض مطروح والبحر الأحمر موجود في الجدول المنشور نفسه، فاحتفظنا بالصفين للمراجعة بدون اعتماد آلي. الإجمالي الحكومي مقروء من الصف المنشور، والخاص متطابق مع مجموع المحافظات. مفيش تعديل للإحصاءات الرسمية.

## Recorded acceptance

| Run | EGY | TZA | BDI | STP | TP | FP | FN |
|---|---:|---:|---:|---:|---:|---:|---:|
| R7.1 direct | 43 | 0 | 0 | 8 | 51 | 99 | 58 |
| R7.2 direct | 54 | 34 | 11 | 8 | 107 | 2 | 2 |
| R7.2 production | 54 | 34 | 11 | 8 | 107 | 2 | 2 |
| R7.2 registered Processing 3.40.6 | 54 | 34 | 11 | 8 | 107 | 2 | 2 |
| Optional OpenCV production | 54 | 33 | 11 | 8 | 106 | 3 | 3 |

Egypt recall 96.43% exceeds 85% and 48 cells. Global sample precision, recall and F1 are each 98.17%, exceeding the 95% precision and 90% recall criteria and 99 cells. In the optional run an unresolved Mtwara label adds a miss. Two CAPMAS totals matched, no directional swaps among four Sinai records, no duplicate scored keys and no dropped stage identities. These thresholds apply to the labelled sample only. Unlabelled sector precision cannot be derived from these totals. For reproducibility, see [local checks](local.txt).
