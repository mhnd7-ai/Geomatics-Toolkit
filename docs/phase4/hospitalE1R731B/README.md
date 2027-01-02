# Hospital E1-R7.3.1-B · experimental local inference

Baseline [52e0b61](https://github.com/mhnd7-ai/Geomatics-Toolkit/tree/52e0b619a029ba56d7341be9bc2372f342cf667c) • [configuration, engines and licenses](providers.md) • [summary](summary.csv) • [candidate audit](review.csv) • [registered 3.40.6](q340/metrics.csv) • [registered 3.44.16](q344/metrics.csv)

## Evaluation boundary

* Original gate uses the existing registered enhanced mode, four original PDFs and pinned page/language selections. [Egypt](q340/cells.csv) contains two unresolved government rows. Page 30 pairs English Red Sea with Arabic Matrouh (8) and English Matrouh with Arabic Red Sea (15). Both strings appear in the source layer too. Preserve both warnings and both errors until independent geographic adjudication.
* Development uses [nine existing publications](../hospitalE1R73/references.json). The pilot seven account for 22 cells. The other 22 are the last two publications (Jordan/ESCWA and Saudi history), already within 44. Never add them again. [R73](r73) searches whole originals without page numbers or language hints. Text layers including old OCR layers are eligible there. [Pixels](pix) uses the same labelled pages as one-page raster PDFs, independently of section discovery. No answer, coordinate, header, geographic hint or expected year is given to the worker. Page selection for this test is explicit, so it cannot establish end-to-end page recall. R731A vision used document language hints and other rendering settings. The new local_pixels control is the matched baseline.
* [Holdout](holdout.json) was transcribed and frozen at e59495d before implementation. Two separate publications, three raster pages. Jordan 2024 p192 includes governorate rows and the total, p308 includes overlapping statistical years from other publications. Mauritius foreword p3 refers to June 2024 despite the report title. Single reviewer, not certified ground truth. No retuning from these results. [Reserved links](reserve.txt) were excluded. Never aggregate splits.
* Original position-based scoring is retained. Numeric strip matches require exact cardinality and order. In each labelled window an incorrect prediction adds a false positive and the missed reference a false negative. Missing predictions yield undefined precision if no predictions exist. With-year requires a non-null reference year and a matched numeric value. These are retrieval metrics before review, including disputed alternatives ranked first. They do not verify the place, sector, date, header hierarchy or publication-wide precision. Read the counts outside the labels. Times are individual runs under concurrent load. RSS is Linux ru_maxrss for parent and largest child separately, not additive process-tree RAM. CPU seconds include children. Shared branches inherit the hybrid run timings in JSON, not separate measurements. The PP branch uses Tesseract header/rotation assistance. Clean Tesseract uses OpenCV and the same panels. Neither is a standalone provider test.
* Algeria A4 p20 explicitly dates the parenthetical public breakdown. The wrapped EPH row inherits only that statement. The following private sentence does not repeat a year. A3 p10 says “à ce jour”. No automatic dating from a file name or publication. Unmarked Arabic years on image-only pages remain ambiguous, including a leading mark misread as a dash.
* [Review](review.csv) revisits all 803 R731A non-target candidates with original cited file, page, geometry, row, column, header, token, year and rationale. Join file to the nine-document manifest for publisher, URL and SHA. Relevance means scope evidence only. No value was promoted. Exact duplicates use file/page/box/value. This cannot exclude semantic duplicates across editions. Of 627 Saudi entries, 36 concern dated sector series, 559 have unresolved sector/time assignments, 27 lack sufficient alignment evidence and 5 are bed-count context. The remaining documents contribute 80 relevant and 96 ambiguous entries. No exact duplicate found. Do not assign the entire international compendium to one country.

## Reproduction

Run from the repository root on Linux. Obtain matching official PDFs under the manifest file names, verify their hashes, install the optional worker separately only if desired, and set the trusted interpreter path in the test shell. The development and holdout PDFs are not bundled. Use Python 3.12, Poppler 26.05 and Tesseract 5.5 with eng, ara, osd, fra and por for these standalone runs. Changes in rendering can change hashes. Re-score without moving labels. The raster stage verifies no extractable text.

```bash
set -e
export PYTHONPATH=.
D=docs/phase4/hospitalE1R731B
R=docs/phase4/hospitalE1R73/references.json
Q=qa/phase4c4
out=$(mktemp -d)
mkdir -p "$out"/{pix,hold,r73}
python "$Q/raster_r731b.py" "$DEV_PDFS" "$R" "$out/dev"
python "$Q/raster_r731b.py" "$HOLD_PDFS" "$D/holdout.json" "$out/test"
for i in {0..8}; do
  python "$Q/intel_r731b.py" "$DEV_PDFS" "$R" "$out/r73" intelligent "$i"
  for mode in local_pixels ai_pixels; do
    python "$Q/intel_r731b.py" "$out/dev" "$out/dev/manifest.json" "$out/pix" "$mode" "$i"
    if (( i < 3 )); then
      python "$Q/intel_r731b.py" "$out/test" "$out/test/manifest.json" "$out/hold" "$mode" "$i"
    fi
  done
done
python "$Q/model_r731b.py" "$out/dev/8.pdf" "$out/dev/manifest.json" warm
python "$Q/summary_r731b.py" "$out"
python -m unittest discover -v
python scripts/build_plugin.py "$out"
cmp dist/survey_tools-1.10.1.zip "$out/survey_tools-1.10.1.zip"
```

Run review_r731b.py with DEV_PDFS, R and an output CSV on the **A** source tree with the B QA script on its path to reproduce the historical inventory. The recorded review reused locally re-extracted A JSON. For each QGIS host put the extracted plugin parent and QGIS Processing plugins on PYTHONPATH, use the QGIS Python interpreter and QT_QPA_PLATFORM=offscreen. Run hospital_r71.py with no worker. Run model_r731b.py with the raster 0.pdf, manifest.json and local argument. Then enable the worker and run with 8.pdf and manifest.json without local. Run measure_r72.py ORIGINAL_DIR ISO processing OUT/ISO-processing.json in separate processes (EGY TZA BDI STP), then score_r72.py OUT SCORES processing. Never copy model weights to the plugin.

## Measured results and audit

|Run|Numeric TP / FP / FN|With year|Outside labels|Elapsed s|
|---|---|---|---|---|
|A vision historical, language hints|16 / 0 / 28|10|7|102.493|
|B local pixels auto|13 / 2 / 31|10|0|44.398|
|B PP numeric branch with header assistance|31 / 4 / 13|16|69|shared|
|B hybrid images only|44 / 0 / 0|27|69|297.594|
|B automatic originals, includes existing text|44 / 0 / 0|42|792|911.707|
|Holdout images, local|4 / 0 / 20|0|7|25.720|
|Holdout images, hybrid|4 / 0 / 20|0|7|101.416|

The 44/44 image score meets the development goals only. The PP branch alone misses four documents. The heuristic table reader has limited transfer to unfamiliar headers, multiline rows and prose. The hybrid finds only four Jordanian cells on the holdout and none on the second Jordan page or Mauritius. All four came from existing OCR. Precision on these four predictions says little about wider reliability. No evidence of an improvement on unseen documents. All 69 extra image readings require review. Automatic whole-document output has 11 fewer non-target readings on the ESCWA compilation than A with its manual language hint. Coverage outside labelled cells is unknown. Historical evidence remains intact.

The first automatic Algerian run stopped on an unavailable rus pack after script identification. After adding a logged installed-language fallback the complete 127-page document finished in 502.114 s. The longest reports remain expensive. An initial unbounded supplemental inference trial on the Jordan volume was stopped before scoring and replaced by the selective large-document policy. Captures are per-document development runs, not simultaneous controlled speed trials. The diagnostics fields were expanded during the run. Final packaged integration was rerun after compatibility and chart-warning edits. The final chart warning affects review metadata only. No combined process-tree or GPU measurements. On one Saudi page the first and second local model calls took 19.55 and 14.91 s in the same worker including a 1.38 s cold model startup. The worker uses 23,947,312 bytes of weights. Full hybrid image pipeline peak child 863,964 KiB versus 68,704 KiB local. Prefer native discovery by default.

[Local tests](validation.txt) include Python 3.12.14 unittest discovery, Bandit -r survey_tools scripts -ll -ii, reproducible ZIP comparison between two Python interpreters, 99 QGIS 3.40.6 workflows, host tests and clean-profile Desktop 3.40.6 unload. [Registered Linux 3.40.6](q340/registered.txt) and [3.44.16](q344/registered.txt) tested the ZIP with and without the worker. Both produced 107/109 on the original gate, matching prior cell-level output byte for byte. The two new real raster smoke cases use 0.pdf with Tesseract and 8.pdf with PP-OCR. Neither smoke case is an independent holdout. Separate unit cases simulate a timeout, cancellation, disabled provider and corrupt weights. No new service, official figure, project dataset, dependency installation or schedule is activated by the plugin.
