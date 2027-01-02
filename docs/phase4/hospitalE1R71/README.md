# Hospital E1-R7.1 · review evidence

Baseline commit 113613687c2f065b05a8790bf49be74c236cb42d. Experimental 1.10.1. No edits to the statistical series.

## Defects and behavior

* The old precomputed path put candidates behind a five-item stream check but returned legacy three-item text tuples. Its exception handler also allowed a successful native substitution on failure. Enhanced now consumes candidates directly once, carries their source coordinates, engine, confidence, warnings and validation flags to review.jsonl and writes the existing comparison file. The low-level enhanced iterator stops after its own results. Empty extractions and failed pages report errors. Cancellation propagates.
* Processing stringifies YEAR. Blank strings and strings such as 2024 reached an integer comparison. Blank is now unknown, four-digit years are normalized and enhanced Gregorian/Buddhist references must match the supported period. Supplied dates do not count as document evidence. No year is inferred from retrieval time.
* Short image tables can fail structured table detection. The reviewed field/width or a narrow-table header can now use lines from the winning pass without another OCR call. An explicit field is a reviewer assertion, not independent verification. Every OCR reading still needs independent review. An unreadable count stays null.
* The recognizer no longer installs placeholder modules into the host Python interpreter when optional image dependencies are absent.

## Reproduction

Extract the corresponding tracked ZIP to a fresh directory for each run. Set PYTHONPATH to that directory, with Poppler and Tesseract (eng+ara) available. Use the [CAPMAS bulletin](https://www.capmas.gov.eg:8080/Publication/Pdf/fe3d253e-f2bd-4333-ab12-c041bad1738c.pdf) matching the SHA-256 in both traces. Run the R7.1 instrument against each package.

    OMP_THREAD_LIMIT=1 python qa/phase4c4/trace_r71.py /path/to/bulletin.pdf

[Baseline](baseline.json) fails the routing assertion as expected. [Rebuilt package](trace.json) passes. Three pages × two DPIs × two segmentation modes = 12 distinct recognitions in both runs. The unused text preflight and legacy reread are gone. Timings are single observations under variable load, not speedup estimates.

55 candidates in order, including one nonnumeric reading, do **not** mean 55 correct observations. For example Port Said can be truncated to Port. Optional OpenCV changed the output to 54 candidates on a separate run. No precision, recall, geography or coverage improvement is inferred. These are routing tests, not validation of statistical content.

## Verification

[Local excerpts](local.txt) include the five new unit methods run against the old ZIP (subtests cause more failure entries than methods). Run python -m unittest discover -v after rebuilding. A run before regenerating dist failed four package consistency checks. Rebuilding twice with Python 3.12 and system Python produced identical bytes and passed ZIP CRC verification.

The registered Processing test in qa/phase4c4/hospital_r71.py runs inside frozen826b.py under both packaged thematic CI jobs. It renders synthetic two-page PDFs locally, exercises the real provider and Tesseract, checks the four expected readings, invalid-year rollback, absent/blank/int/string YEAR and mixed PDF auto/never/always behavior. Synthetic numbers are not hospital statistics. For the additional local CAPMAS Processing check use page 30, eng+ara, EGY, enhanced, YEAR string 2024, no column override. The old package logged a type error then emitted 28 native rows. The rebuilt ZIP emitted 28 OCR review rows. Desktop repeats the workflow suite and is not an additional set of unique tests.

## ملاحظة للمراجع

الوضع المحسّن بيحافظ على نتائج القراءة الضوئية حتى لو المستند فيه نص أصلي. لو فشل الاستخراج، راجع اللغة والصفحات ورقم العمود. غياب السنة معناه إنها غير معروفة. كل القراءات محتاجة مراجعة مستقلة قبل الاستخدام، وملف المقارنة لا يثبت صحة الرقم.
