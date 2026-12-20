# Survey Tools 1.8.0 · Advanced QGIS automation

Experimental, local files only. [Windows lab](../dist/Geomatics-QGIS-Phase3D-Testing-Kit.zip) · [Checksums](qa/phase3d/downloads.sha256) · [الدليل خطوة بخطوة](qa/phase3d/laptop-ar.md) · [Desktop evidence](qa/phase3d/desktop) · [Limits](qa/phase3d/release-readiness.md)

## Installation and quick start

Use **Download raw file**. Extract the outer kit to a short local path. Leave the ZIP in 01-Plugin compressed. Create a disposable QGIS 3.x profile under Settings → User Profiles, enable Processing in Plugins → Manage and Install Plugins and use Install from ZIP. Open 03-QGIS-Project/SurveyLab.qgz. The project uses seven local layers and a reusable layout. Keep its siblings together.

Open Plugins → Survey Tools → Automation → **Run Full Workflow**. Select a profile, primary file, optional second input in the same directory and an empty output directory. Enter a new preset filename. Declare units and references on page two. Choose inserts, resolution and data exports on page three. Run saves a new workflow beside the primary input, enables checkpoints and submits a QgsProcessingAlgRunnerTask. Report formats are bundled. Calculations are selected by project type. For finer control edit individual steps in the builder before running a saved document.

من قائمة Plugins افتح Survey Tools ثم Automation. اختار العربية واضغط **تشغيل سير العمل الكامل**. اشتغل على النسخة التعليمية. اختار مجلد نتائج فاضي واسم إعدادات جديد. لو المرجع الرأسي مش معروف ما تقارنش المناسيب. للحالات الجاهزة افتح ملف JSON من مجلد 05، امسح اختيار الدفعة، اختار مجلد جديد واضغط تشغيل الملف المحفوظ.

## Worked projects

Open JSON → 05-Full-Workflow-Presets → A, B, C or D. Clear batch first. Choose Output folder and Run saved workflow. Alternatively pick Run JSON workflow in Processing and supply WORKFLOW and OUTPUT. All source paths resolve relative to the JSON. Relative paths may not escape its directory. A saved document can be adapted to a batch by using the existing $input placeholder. Keep the field schema and CRS consistent across inputs.

| Preset | Declarations | Checks and deliverables |
|---|---|---|
| A | survey_points.csv, projected metres EPSG 32635, synthetic height reference, target 4326 | 3 points, validation and preview, safe copy, transformed GPKG/CSV, mapped coordinates and survey quality. First XY near 29.907223 and 31.205326, last Z −0.25 m |
| B | neighborhood_services.gpkg, neighborhoods, schools, district, population, EPSG 6933 | Assignments, count, density and rates, 4 atlas pages. Counts 2/0/1/1. Missing and zero population leave rates undefined |
| C | qgis_field_practice.gpkg, parcel, EPSG 32636 | Preview, clean, polygon validity and overlaps. Ellipsoidal area 1200.9606 m², perimeter 140.0560 m. Ring schedule includes closure. Repair requires opt-in |
| D | survey_points.csv and revisit_points.csv, 32635, same synthetic benchmark, horizontal 0.03 m, vertical 0.02 m | IDs 101 within, 102 review, 103 missing, 104 new. Real unscaled XY displacement segments when present. The example has vertical-only change |

Read 10_summary.txt or JSON, 10_summary.xlsx and workflow-report.json. Numbered outputs are flat files and report directories. Each table report includes PDF, CSV, JSON and XLSX. Counts aggregate rule occurrences, including rechecks. Inspect individual reports to separate persistent issues from corrections. “Success” means execution succeeded under the selected policy. Review warnings before use.

## Rule reference

Use the searchable builder or Advanced JSON. Each operation consumes earlier typed outputs. A layer reference is {"step":"read","output":"layer"}. See kit folders 06 and 07 for runnable examples.

- clean, inspect_data and inspect_coverage take layer, destination (new directory) and options. inspect_coverage also takes areas, a polygon layer in the same CRS. Return value is layer. Gate operations never modify the layer.
- Choose mode preview (default), safe or advanced. Safe trims non-ID text in a copy. Advanced requires approved=true in a reviewed document. Preview shows candidate edits without applying them. Pass the same policy fields when comparing previews. Transform accepts trim, upper, lower or casefold. replacements maps each field to old/new strings. numeric lists textual numeric fields to normalize without changing the schema. Empty values stay missing. Decimal parsing uses a period. An invalid input type is flagged.
- Set id, required (field list), formats (field to integer, text, number or digits), ranges (inclusive number pairs), count, population, geometry (point, line or polygon), single, overlaps, units (m or degrees) or expected_crs. No coordinate reference is guessed. Survey CSV requires a user declaration. Z is carried unchanged through horizontal transformations. Use vertical for a declared shared datum and z_range for inclusive limits in source Z units.
- near is an XY tolerance in layer units. Default 0 disables proximity checks. Geographic values are degrees. vertical_tolerance compares Z on coincident or nearby points with a declared reference. bounds uses xmin,ymin,xmax,ymax. Possible axis reversal is a warning sign for manual investigation. No automatic swap. Precision is decimal places for proposed or approved XY edits. No Z rounding. Exact duplicates use XY for individual points and WKB for other geometries. GEOS repair is limited to valid same-type 2D results. Unsupported changes fail closed.
- Only run gap tests against a declared expected polygon coverage. Positive-area overlap and any uncovered area are findings. No arbitrary sliver tolerance. Check the squared units. Services touching boundaries or multiple polygons require review. In QGIS open issues.gpkg when present, choose Open Attribute Table, select a row and Zoom map to selected rows. Empty features have no map location.
- stop=critical blocks critical findings. errors also blocks Error. approved with approved=true permits non-critical issues. Critical findings always block gated operations. Preview is observational. Strict XYZ import may reject malformed rows before inspection. Numeric point IDs are positive integers in the original supported range. Project imports retain padding. Comparison rejects inconsistent spellings of the same numeric ID.

## Monitoring and layout

Open Execution monitor during an editor run. Pause takes effect at the next step boundary. Resume or cancel before closing. CPU seconds and Linux RSS belong to the entire process. No ETA is shown for heterogeneous steps. Enable history under Home → Settings. Monitor retention is 1–200 local outcomes searchable by workflow code, run ID and status. Export writes the last completed run without paths. Clear removes monitor history. QGIS Processing history is managed separately.

Auto ↔ Free enables movable nodes. Snap uses 20 canvas units. Ctrl-select, Align, Group, Note, Copy and Paste work on the selection. A shared group label selects peers for movement. Drag compatible output to input to rewire. Required connections cannot be left dangling. Remove dependent nodes first. Undo/Redo use the JSON document. Save as a new file. Optional visual.manual, visual.snap and visual.nodes store integer XY, group and note by step ID. Remove visual for older readers. Layout never changes dependency order.

## Recovery

Select New checkpoint or use the wizard. For a stopped job reopen the identical file, reselect the same batch and output directory, choose Resume or retry, then Run. Retry in the monitor uses the current job selection. Review checkpoint displays completed step count. Answer No to keep it. Yes removes only the checkpoint. To restart choose a different empty directory and New checkpoint.

A schema-1 survey-checkpoint.json binds engine version, workflow, paths, batch order, input hashes, dependencies and completed output digests. In-memory steps are replayed and saved exports verified. A cleaned layer can reopen from its GeoPackage. Attempts use new report names. A crash between publication and checkpoint persistence can leave an unverified file. Preserve it for review and restart in a fresh directory. Never edit a journal to bypass validation. Use closed, immutable local inputs without WAL sidecars. Avoid network shares and concurrent writers.

## Output options and development

export_xlsx accepts layer, directory destination and options with language, units and project. Report options include maps, dpi (72–300), grid, legend, scale, north, overview, label, title, theme and highlight (feature IDs). The north arrow is grid north. Scale bars use projected grid metres. Insets show the source extent. Reports use a bounded label count and avoid intersecting label boxes. QA markers can coincide. Do not infer ground distance from an unprojected map. [Builder and atlas reference](phase3b.md).

The compiler in survey_tools/presets.py returns normal v1 steps. Register handlers in automation.Host.registry. Keep rules in rules.py and quality.py. Preserve the worker boundary. Build the plugin first, then use QT_QPA_PLATFORM=offscreen /usr/bin/python3 qa/phase3d/build.py /tmp/new-kit.zip under Debian with QGIS Processing, Qt 5, GDAL and DejaVu Sans. The lab reuses the 3C synthetic project. Use a fresh path. The package builder includes all top-level runtime modules. [Reproduction and evidence](qa/phase3d/README.md).

## 1.8.1 experimental changes

Open Plugins → Survey Tools → Automation. Use Run Full Workflow for a new project. Numbered folders and the extra feature workbook are optional. The wizard saves JSON beside the inputs and needs an empty output directory. Save a new copy for changes. Maps stay in the report PDFs. Structured projects write logs to 09_Logs and summaries to 10_Final_Summary. Legacy workflows retain their original paths. Do not mix existing exports and new runs.

In 05-Cleaning-and-Validation run preview.json, select Review changes → review → review/report.json, then filter by severity and rule. Click a row for its marker where available. Select safe only resets all rows, including hidden rows. Check individual proposals to approve, leave others unchecked. OK edits the current workflow. Use Save as next to the input under a fresh name, then run in a different empty output folder. An unmatched approval fails closed. The result is a new layer, never an in-place correction. Do not submit a preview from another dataset.

For a disconnected draft right-click one gold input. Reconnect by dragging a compatible earlier output or undo. Execution and saving require valid links. Export v1 omits layout metadata. Use F to fit the graph, Ctrl+C/V to copy/paste on the canvas, Ctrl+Z to undo.

من قائمة الإضافة افتح الأتمتة. راجع القيم قبل الموافقة واحفظ الإعدادات باسم جديد جنب البيانات. استخدم مجلد نتائج فاضي لكل تشغيل. [دليل جلسة القبول](qa/v1.8.1/final-acceptance-ar.md).
