# Survey Tools 1.8.0 experimental guide | دليل النسخة التجريبية

Use a fresh QGIS 3.40+ 3.x profile with Processing enabled. Download the [plugin](../dist/survey_tools-1.8.0.zip) and verify the [SHA-256](qa/phase3d/downloads.sha256). Keep the ZIP compressed and install from Plugins → Manage and Install Plugins → Install from ZIP. Make a separate writable copy of [examples](../examples) preserving names. Never use original field data for acceptance tests.

## Home and builder

Plugins → Survey Tools → Home searches 19 tools and four automation shortcuts. Ctrl+F focuses search. Favorites persist locally. Settings enables recent items and outcomes for the survey dialog and workflow editor. At most eight recent tool numbers and thirty tool/status pairs are retained. Disabling pauses recording. Clear removes both lists. The native Processing toolbox has its own history.

Automation → Visual builder opens the same v1 document as Advanced JSON. Select a template, drag from the operation list or double-click to add. Choose an earlier output in the parameter form. Drag a teal output to a gold input to rewire. Double-click a node to edit. Use Copy step, ↑, ↓, Remove, Undo, Redo, Reset or Preview. Drag blank space to pan and Ctrl+wheel to zoom. Fit shows all nodes. Layout is automatic. A forward reference, incompatible port or cycle is rejected. IDs and operation names are stable English tokens. Invalid edits stay visible in JSON. Save as creates a separate workflow. Save next to inputs, choose a fresh existing output directory, run and wait for the result before closing QGIS. Color indicates running or final state, with failures prioritized across files. See [batch inputs and cancellation](batch.md).

## Atlas

Run [atlas.json](../examples/atlas.json) from the editor without batch inputs. Or load neighborhoods and schools from [the fixture](../examples/neighborhood_services.gpkg), then open Processing → Toolbox → Service atlas (surveytools:atlas). Choose district and population, then a **new** output directory. Use valid non-overlapping polygons and single service points on one projected metre grid. Strict interior counts exclude boundary points. Overlaps can count a service twice. Filtering defaults on. The overview intentionally shows context polygons. Main map labels number visible services, not source feature IDs. Inspect [statistics and bounds](qa/phase3b/samples/pages.csv) with [the map book](qa/phase3b/samples/atlas.pdf).

The workflow operation atlas takes two layer references, name and population field names, destination and options. Options include language (ar/en), title prefix, color (#RRGGBB), margin (0–100 percent per side), scale (0 auto or integer denominator), dpi (72–600), filter, legend, labels, overview, png and individual booleans. Fixed scales must fit the coverage plus margin. Combined A4 PDF and pages.csv always accompany the optional exports. Scale is projected grid scale. Area uses the WGS84 ellipsoid. Density is population divided by area in km². Service rate is count × 10,000 / population. Missing and zero denominators give no rate.

Only the interactive Processing algorithm accepts a project layout. Import a trusted QPT into the project first. Use one A4 landscape page, an unrotated map and optional label item IDs title, fid, page, services, population, area, density and rate. Each clone uses the filtered layers and requested extent for all maps. Project layout rendering is rasterized on the main thread and may block. Scale, legend, styling, title placement and overview behavior depend on the template. Avoid data-defined layer overrides and external content. The built-in layout is recommended for predictable filtering, scale and inset. Verify your own template page by page.

## Reports

Run [reports.json](../examples/reports.json) to generate six reports. Each output is a fresh folder with report.pdf, report.csv (UTF-8 BOM) and report.json. PDF pages hold up to 25 rows, repeat headings, round displayed values and elide long fields. Use JSON for full values. CSV prefixes formula-like strings. Treat survey files and reports as confidential. Choose summary=true to omit detail rows in all formats. This still scans input records. The last page shows totals, status distributions when available and calculation context. Maps are separate atlas outputs.

| Operation | Required input | options.type and meaning |
|---|---|---|
| layer_report | layer | quality lists geometry/duplicate warnings, coordinates exports single XY(Z), area reports WGS84 ellipsoidal m² and perimeter m, distance reports consecutive straight single-line segments in grid m and clockwise degrees from grid north, population reads district, population, service_count, area_km2, pop_km2, svc_10k from the example indicators |
| comparison_report | rows from compare | comparison reports ΔE, ΔN, ΔZ and horizontal shift in m |
| file_report | source relative JSON ≤16 MiB | traverse uses [Bowditch inputs](../examples/loop.json), batch or workflow summarizes a previous workflow-report.json by dataset ordinal |

Every report needs destination and options. Specify type plus optional project, surveyor, organization, language, crs, units, summary and a local PNG logo up to 2048 px per side. Generated time includes UTC offset. Layer CRS takes precedence. Do not supply unverified metadata. For distance use load_layer with qgis_field_practice.gpkg and alignment, then layer_report. For batch and workflow save a new v1 file beside a completed run log with these steps. Choose another output folder.

```json
{"version":1,"steps":[
  {"id":"summary","operation":"file_report","params":{"source":"workflow-report.json","destination":"totals","options":{"type":"batch"}}},
  {"id":"detail","operation":"file_report","params":{"source":"workflow-report.json","destination":"steps","options":{"type":"workflow","language":"ar"}}}
]}
```

## Developer notes

Host.registry extends standalone operations per invocation. Keep host imports out of the CLI. Validate parameters in workflow._parameter before dispatch. Reuse the ordered planner and the output reference use counts. ComparisonRows retains only numeric IDs, status and four doubles. Public compare_points still yields complete observations. Ordered engine inputs use a merge scan with a dictionary restart on disorder. pages.collection stages on the destination filesystem and fails on an existing directory. Never infer success from a file alone. Rebuild after any runtime changes. See [QA and limitations](qa/phase3b/README.md).

## الاستخدام بالعربي

من الإضافات افتح أدوات المساحة ثم الرئيسية. ابحث باسم الأداة، أو افتح الأتمتة واختار قالب. اسحب عملية من القائمة وعدّل المدخلات، ووصل المخرج الأخضر بالمدخل البرتقالي لخطوة لاحقة. احفظ باسم جديد جنب ملفات الأمثلة وشغّل في مجلد فاضي. راجع ملف النتائج قبل استخدام المخرجات. افتح atlas.json للأطلس وreports.json للتقارير. الإلغاء ممكن يتأخر في عمليات QGIS الداخلية. السجل اختياري وبيتمسح من الإعدادات. راجع [خطوات اللابتوب ومعايير القبول](qa/phase3b/laptop-ar.md).
