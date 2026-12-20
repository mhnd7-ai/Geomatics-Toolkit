# Repeat survey workflow | مقارنة رفعتين

From the repository root in a clean Python 3.10 or 3.12 environment, run the following commands. No desktop host is required.

من مجلد المشروع شغّل الأوامر دي في بيئة بايثون مستقلة. مش محتاج تفتح برنامج مساحة.

```sh
python -m pip install -r requirements.txt
python -m scripts.workflow examples/repeat_survey.json
```

Open [the workflow](../examples/repeat_survey.json) and inspect the new `examples/repeat_report.csv`. The comparison uses the same CSV inputs, point numbers, field order and signed differences (observed minus reference) as [the existing tool](../compare_surveys.py). Horizontal and vertical tolerances are inclusive. Missing differences stay blank.

افتح التقرير في مجلد الأمثلة. النقطة 101 عند حد السماح الرأسي بالضبط و102 محتاجة مراجعة. الفرق هو الجديد ناقص القديم. الخانة الفاضية معناها إن النقطة مش موجودة في واحدة من الرفعتين. غيّر اسم ملف الناتج قبل إعادة التشغيل عشان تحافظ على التقرير القديم.

| Point / النقطة | Status / الحالة | ΔZ (m) |
| --- | --- | --- |
| 101 | within / داخل السماح | +0.02 |
| 102 | review / راجع | +0.04 |
| 103 | missing / غائبة | |
| 104 | new / جديدة | |

## Save a copy and run it | حفظ نسخة وتشغيلها

Run this Python snippet from the repository root. Pick unused names for both files. Keep the inputs in the same folder as the saved workflow or in a subfolder.

احفظ نسخة باسم جديد جنب ملفات الرفع. اتأكد إن الملفين على نفس الشبكة المسقطة بالمتر ونفس مرجع المناسيب، وعدّل رمز EPSG والمرجع والسماح حسب شغلك. المحرك ما بيحوّلش الإحداثيات، وملفات CSV ما بتثبتش المرجع الفعلي.

```python
from pathlib import Path
from scripts.workflow import load_workflow, run_workflow, save_workflow

path = Path("examples/check.json")
job = load_workflow("examples/repeat_survey.json")
job["steps"][1]["params"]["destination"] = "check.csv"
save_workflow(job, path)
print(run_workflow(load_workflow(path), path.parent))
```

## Version 1 contract

- Use integer `version` 1 and a nonempty ordered `steps` array. Each step has exactly `id`, `operation` and `params`. Use unique, non-sensitive IDs starting with an ASCII letter, then letters, digits, hyphens or underscores (64 characters maximum). IDs appear in logs.
- `compare` accepts two relative survey filenames (`reference`, `observed`), finite nonnegative numbers `horizontal_m` and `vertical_m`, one projected metre `epsg` integer and a shared nonempty `vertical_datum` label. Confirm both surveys use that grid and height reference. CSV cannot verify this declaration. Results stay in memory.
- `write_csv` accepts `rows` as an explicit earlier output, e.g. `{"step":"revisit","output":"rows"}`, and a new `destination` ending in .csv. Paths are relative to the workflow directory. Use an existing directory on a local filesystem. The portable exclusive-copy fallback is visible while copying. Each report is published separately after closing the temporary file. Existing files are never replaced.
- Pass a zero-argument callback such as `cancelled=event.is_set` to check cancellation before each step. The next step becomes `cancelled`, the rest `skipped`. A failure skips dependent steps and allows independent work to continue. Completed reports remain. There is no mid-step cancellation.
- CLI exit codes are 0 for success, 1 for unsuccessful execution and 2 for configuration or preflight errors. The JSON log includes step IDs, statuses, elapsed seconds, counts and sanitized errors. The whole plan is validated before execution. CSV contents are parsed during comparison.

## QGIS and batch extension

The engine now lives in [survey_tools/workflow.py](../survey_tools/workflow.py). The original CLI and import path are retained. [Batch processing](batch.md) uses the same plan and executor with additional file bindings, progress and cooperative checks during supported operations. The packaged QGIS registry uses host CRS validation without importing pyproj. Version 1 documents now have explicit limits of 256 steps and 1,048,576 characters.

See [Phase 3B](phase3b.md) for the visual editor, reporting options, atlas and filesystem limitations.

## Phase 3D extension

[Host operations and layout metadata](phase3d.md) preserve the ordered v1 step format. Standalone Python can still run the original registry without QGIS. Remove the optional top-level visual key before sharing a layout with older versions. They may reject unknown fields or operations.

## Experimental 1.8.1 additions

The version 1 registry adds diagnose with source (numbered XYZ CSV), destination (new directory) and mode (preview or quarantine). Diagnostics are local JSON Lines. Quarantine also writes valid.csv for separate strict import. Never infer completeness from a valid subset. Preview and safe trim do not round coordinates. Approved advanced policies can include accepted tokens from the issue JSON. An empty token list rejects every proposal. Review tokens bind field names, ID, CRS, geometry, attribute snapshot and proposed value.

Quality options near (native XY) and near_m (metres for single points, referenced ellipsoid on geographic inputs) are alternatives. sliver_area defaults to zero and ignores overlap or gap areas at or below that threshold in squared native units. Use an appropriate projected CRS. Vertical tolerance uses declared Z units with a required datum declaration. GIS equality is XY topology. Report layout accepts map, statistics or table. selected is an integer feature ID array for single-layer maps. It changes the map only. export_xlsx supports a sheet role from the allowlist in workflow.py. See [identity rules, limits and status](qa/v1.8.1/limitations.md).

For development run qa/v181/stress.py and qa/v181/restart.py from the root under system PyQGIS. For packaging run scripts/build_plugin.py dist, preserve the runtime commit and digest, then build the kit with qa/v181/build.py and a new output ZIP path. The kit uses the tracked synthetic lab and current QA evidence. Regenerate the acceptance evidence after a runtime change.
