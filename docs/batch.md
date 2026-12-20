# QGIS automation and batch processing | أتمتة الدفعات

## Install and run

1. Install [Survey Tools 1.8.0 candidate](../dist/survey_tools-1.8.0.zip) using **Plugins → Manage and Install Plugins → Install from ZIP** in a fresh QGIS 3.40+ profile with Processing enabled. Keep the ZIP compressed. Download the [examples](../examples) folder separately with its original layout.
2. Open **Plugins → Survey Tools → Automation**. Select English or Arabic. Open a JSON file, edit it if needed, then **Save as** a new JSON file beside its fixed inputs. The editor uses plain JSON. Run reads the saved file again.
3. Select an existing empty output folder. For a fixed workflow leave the batch selection empty. For a template select either multiple files or one input folder. **Clear batch** returns to fixed mode. Folder scans include matching regular files directly inside the folder and skip symlinks.
4. Choose whether to continue after a failed file. Run, check the current basename and step, or cancel. Inspect `workflow-report.json` and open outputs manually. Use a new output directory for another run.
5. The Processing Toolbox also exposes **Survey Tools → Run JSON workflow**. Parameters are WORKFLOW, FILES or FOLDER, CONTINUE and OUTPUT. The REPORT result points to the JSON log on success. Processing signals an unsuccessful run when any dataset fails or cancellation occurs. If execution started, check the log for individual outcomes.

## تجربة على اللابتوب

1. افتح ملف مستخدم جديد في QGIS وفعّل Processing. ثبّت ملف ZIP من مدير الإضافات من غير فك الضغط. نزّل مجلد الأمثلة مع ملفات البيانات.
2. من قائمة الإضافات اختار أدوات المساحة ثم الأتمتة. اختار العربية واتأكد إن اتجاه الواجهة من اليمين للشمال وإن محرر JSON سهل القراءة. جرّب الإنجليزي كمان.
3. افتح `points.json` واختار مجلد نتائج فاضي. شغّل الملف وافتح طبقة result. لازم تلاقي ٣ نقط على EPSG:4326 ومنسوب النقطة 103 يساوي ‎−0.25. جرّب حفظ نسخة باسم جديد جنب ملفات الرفع.
4. افتح `batch_xy.json` واختار مجلد `examples/batch` ومجلد نتائج تاني. اتأكد من وجود ملفين، ومن تسجيل تكرار واحد في ملف غرب. كرّر التشغيل في نفس مجلد النتائج وتأكد إن الملفات القديمة ما اتغيّرتش.
5. جرّب نسخة تالفة من CSV مع ملف سليم. اختبر الاستمرار بعد الخطأ وإيقاف الدفعة. شغّل ملف تجريبي كبير، حرّك الخريطة واضغط إلغاء. راجع حالة كل خطوة في التقرير. سجّل إصدار QGIS وWindows ووقت الاستجابة. بلاش تشارك بيانات حقيقية أو أسماء ملفات خاصة.
6. اقفل البرنامج وافتحه تاني. اتأكد إن قائمة الأتمتة ظهرت مرة واحدة، وإن الأدوات القديمة شغالة. جرّب تعطيل الإضافة وإعادة تفعيلها.

## Workflow reference

The [version 1 contract](workflow.md) also applies here. Reference a vector result with `{"step":"read","output":"layer"}`. Compare emits `rows`. Operations never evaluate JSON as code. Steps execute in file order with typed references. Use unique IDs, at most 256 steps and at most 1,048,576 characters. EPSG codes are integers. QGIS accepts projected or 2D geographic horizontal CRSs. Numbered surveys require a projected metre grid. Ensure a common vertical datum yourself. Horizontal reprojection is not a height correction.

| Operation | Parameters | Result |
|---|---|---|
| import_xy | source CSV id,x,y and epsg | Point layer with text ID |
| import_survey | source numbered survey CSV and epsg | PointZ with point_number, elevation and description |
| load_layer | source GeoPackage and name | Named vector layer |
| validate | layer | Same layer with issue count in log for geometry and exact duplicate XY checks. Advisory only |
| transform | layer and target epsg | Reprojected copy |
| compare, write_csv | [Existing parameters](workflow.md) | Repeat-survey rows and compatible report |
| measure | layer | Copy with WGS84 ellipsoidal length_m or area_m2 |
| count_services | areas and services layer references | service_count and needs_review |
| indicators | layer, population and count field names | area_km2, pop_km2 and svc_10k |
| export_csv | layer and destination | Attributes, plus x,y and supported z for single points. Lines and polygons export attributes only. Use GeoPackage for full geometry |
| export_gpkg | layer and destination | New GeoPackage with layer result |

Use [points](../examples/points.json), [services](../examples/services.json) or [repeat survey](../examples/repeat_survey.json) as fixed workflows. [XY batch](../examples/batch_xy.json) accepts [sample CSVs](../examples/batch). [Lengths batch](../examples/batch_lengths.json) accepts [practice data](../examples/qgis_field_practice.gpkg) with an alignment layer. Use the literal `$input` for the changing source or observed survey. Other inputs resolve relative to the JSON. Every output receives a dataset stem prefix in batch mode. Destination paths are relative to the selected output directory. Use existing subdirectories.

### Portable API

```python
from survey_tools.batch import run_batch
from scripts.workflow import load_workflow, save_workflow

job = load_workflow("examples/repeat_survey.json")
job["steps"][0]["params"]["observed"] = "$input"
save_workflow(job, "examples/repeat_batch.json")
report = run_batch("examples/repeat_batch.json", "empty_output",
                   files=["examples/revisit_points.csv"], continue_on_error=True)
print(report["summary"])
```

Create empty_output first. The portable registry supports compare and write_csv. The host adds operations using a private registry for each execution. The editor submits a QgsProcessingAlgRunnerTask with file paths, a separate context and queued UI updates. The worker opens its own layers. The original project-based neighborhood command retains its main-thread flag.

### Limitations and safety

Use trusted local files and a writable local filesystem. Windows uses no-replace rename. Other platforms prefer hard links with exclusive creation and copying as a fallback. Readers may see a copy in progress. The engine checks the full plan, paths and case-insensitive output collisions before running. Dataset contents are validated during their step. Complete outputs are published independently. Already completed outputs remain after failure or cancellation. Check the report before using a partially successful batch. Invalid preflight creates no report. A disk failure can prevent report creation. The report includes filenames, step IDs, statuses, counts, duration and sanitized errors. Treat it as private. Import untrusted CSV values as text in spreadsheets.

One batch runs at a time per process. Native calls can delay cancellation. Progress is step-based. Jobs are serial and one dataset, its indexes and live layers must fit memory. Split large jobs on constrained laptops. Restarting QGIS during a job, shared network drives and simultaneous writers in other processes have no transactional guarantees.

See [Phase 3B](phase3b.md) for the visual editor, reporting options, atlas and filesystem limitations.

## Optional recovery

In 1.8.0, choose New checkpoint before a long job. Use the identical workflow, file order and output folder for Resume or retry. Leave batch selection empty for the four packaged projects. The [recovery instructions](phase3d.md#recovery) describe refusal cases, cleanup and privacy.

## 1.8.1 recovery

On a trusted local profile, enable Remember local paths for recovery and New checkpoint before running. Reopen Automation → Restore last session, verify the paths and Resume or retry. The editor remembers only one session. Disable path storage to remove the pointer. Review checkpoint can discard the receipt after confirmation. Keep successful files. Use a fresh directory for a restart, incompatible engine versions, expired checkpoints (90 days), changed inputs or an unverified export. Reports from resumed runs carry a numbered suffix. Do not move a live checkpoint. ETA is conditional on comparable completed datasets. Native commands can delay cancellation until the next safe boundary.
