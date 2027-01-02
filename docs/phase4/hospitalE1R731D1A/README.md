# Hospital E1-R7.3.1-D1-A | Development review

**Experimental, review required.** D is now development data. These results do not establish generalization. No D2 evaluation, no automatic approval and no changes to the official ledger. The original [independent failure](../hospitalE1R731D/README.md) stands.

**النتيجة** استرجع المحرك 169 من 186 خلية بكل الشروط في المستندات الأصلية، و92 من 112 في نسخ الصور. تحسنت قراءة الجداول، لكن التعرف على المكان والتاريخ وتجنب المؤشرات غير المطلوبة ما زال يحتاج مراجعة. لم يحقق العامل الاختياري مكسبًا في هذه العينة.

## Evidence

- [Reproduction and scoring](reproduction.md), [prior outputs rescored](before.csv), [new scores](scores.csv), [totals](totals.json). Each QGIS version and route scored independently. Labels are separate from extraction.
- Packaged adaptive Processing review fields for 3.40.6 [light](340-light.json) and [optional worker](340-ai.json), 3.44.16 [light](344-light.json) and [optional worker](344-ai.json). All retained row fields matched across four runs. These exports omit full source text. See the [source index](../hospitalE1R731D/blind.json) and [scope](../hospitalE1R731D/corpus.tsv).
- Enhanced OCR results for [3.40.6](q340/metrics.csv) and [3.44.16](q344/metrics.csv), [row evidence](q340/cells.csv), [195-country frozen ledger comparison](ledger.txt), [tests](tests.txt), [runtime and ZIP SHA-256](runtime.txt), [locked dependency audit](runtime-sbom.json), [setup failures](setup-failures.txt).

## Audit and remediation

PR head 4eb647b2e4c1368024984c264ea68db4217fe9a4 had no pending D1-A changes visible in this environment. The original 367 Python tests passed. Separate older local E1 edits were checkpointed outside this branch. The inaccessible Codespace is not an independently verified source of edits. No literal 2024-only OCR filter was found at that head. The dashboard did hardcode the year and two sector values. It now derives those sectors from edition metadata only for the matching verified year, fingerprint and total. Separate yearly facets are preserved. Tests cover changed year and hash.

- A stale benchmark compared bare Tesseract names to names with an OCR prefix. It now recognizes both and excludes native text. Burundi national evaluation keeps sector observations outside the labelled window.
- CAPMAS page 30 pairs conflicting English and Arabic labels. A bounded OCR-only search located a second same-year table on page 45. The two disputed records required a unique pairing of both beds and hospitals with both names. The original ambiguity remains in provenance. Uncorroborated pairs stay unresolved. This adds OCR work beyond the three selected pages. The call count in the historical metrics is the inherited runner's instrumentation, not a claim that it counts every helper subprocess.
- Sparse PDF text over image annexes caused missed pages. Geometry-aware fallback retries count/bed grids at bounded thresholds. It preserves empty cells, requires count subheaders and checks horizontal arithmetic. Conflicts are quarantined, never repaired by subtracting other values.
- New anchored rules cover annual columns, ownership grids, Japanese count bands and dated statements. The numeric parser rejects malformed and percentage tokens and respects local separators. The adaptive cache revision changed. Rules depend on recognizable structures and can miss new layouts.

## Development measurements

The [D references](../hospitalE1R731D/labels.tsv) contain 186 counts from six positive documents plus Mexico as a negative control. The prior 0 TP, 9 FP and 186 FN were reproduced from saved predictions. All four fresh runs yielded 169 TP, 18 FP and 17 FN under strict scoring. Precision 90.37%, recall 90.86%, F1 90.62%. This misses 95% precision. Repeated Japanese values on another page count against precision. Scores describe the fixed reference scope.

|Input|Reference|Number|Number + period|Number + area|Number + indicator and sector|Joint after quarantine|
|---|---:|---:|---:|---:|---:|---:|
|India|110|106|98|102|106|94|
|Japan|6|6|6|6|6|6|
|Bavaria, Germany|10|10|10|10|10|10|
|Spain|57|57|57|57|57|57|
|Ireland|1|1|1|1|1|1|
|Australia|2|2|2|1|2|1|
|Originals|186|182|174|177|182|169|
|India raster|110|104|102|98|104|91|
|Australia raster|2|2|2|1|2|1|
|Raster only|112|106|104|99|106|92|

Mexico emitted zero counts and the algorithm returned its no-fields error. This is a useful refusal, not a successful export. Fiscal ranges are preserved. The old scalar year test gives 100/112 dated raster matches versus 0/112, while the period-aware test gives 104/112. Raster joint matches drop from 97 to 92 after quarantine, with 18 FP and 20 FN. Precision 83.64%, recall 82.14%, F1 82.88%. Raster trials use the entire five and 27 page publications, not independent additional labels.

The original enhanced gate rose from 107 to 109/109 in both hosts, including 56/56 Egyptian cells. There were 32 additional unlabelled Burundi sector records. No precision claim extends to unlabelled observations.

## Limitations and operations

- The Indian rural and urban figures do not always sum to the printed total. OCR also produced invalid dates, shifted names and a missed rural count. Four Japanese repeats on page 3 and three unrelated Australian raster candidates remain in review. An Australian private count lacks explicit geographic attribution. Human validation is essential.
- No accepted model improvement. The optional route started real isolated workers (see [340](worker340.txt) and [344](worker344.txt) probes). No exported row required model output. Total raster wall seconds were 815.4 versus 887.8 on 340 and 766.2 versus 836.8 on 344, light versus enabled. Concurrent runs on a four-CPU quota limit direct speed comparisons. Default to light.
- Linux 3.40.6 and 3.44.16 Xvfb final Desktop runs exited 0, including 99 workflows, reload and provider removal. The same 99 tests also ran standalone per version. Initial failures included 340 without X or embedded Python paths, and 344 in a minimal root without procfs, random-device handles or all QA dependencies. Supplying those facilities and complete test assets enabled final runs. Earlier native crashes predated plugin registration. This does not identify the underlying native defect or certify repeated shutdown reliability.
- Keep Experimental. Further work should prioritize region and date uncertainty, references mistaken for counts and cold OCR cost. No subsequent phase started.
