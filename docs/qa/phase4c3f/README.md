# 4C.3-F · Planning and rendering / التخطيط والرسم

For an audited polygon measurement choose a numeric classification in
Thematic Style. Each feature gets one graduated color marker on its surface,
including multipart features. This is not an area fill. For counts select
PROPORTIONAL instead for area-scaled circles. Area fills still require
CHOROPLETH JSON with a declared normalized indicator. Leave FIELD blank
for geometry-only points, lines or boundaries. Raster plans are separate.

لتمثيل القياسات اختر التصنيف الرقمي ليظهر رمز داخل كل منطقة. للأعداد
استخدم الدوائر النسبية. يتطلب تلوين المساحات مؤشرًا نسبيًا ووحدة ومقامًا
ومصدرًا. اترك الحقل فارغًا لرسم الشكل الهندسي دون تصنيف.

The 4C.1 packaged test now renders the advertised graduated mode through
Processing, reloads polygon anchors, checks preview colors, interrupts after
PNG creation and retries at the same destination. Existing classification
and international tests remain enabled.

The thematic workflow also runs qa/phase4c3f/bench.py 1000 --polygon
on both Linux hosts. For larger local tests use the same extracted ZIP,
PYTHONPATH and environment as that workflow, with 500000 or 1000000 and
no --polygon flag. Run each size in a fresh process. Inputs are synthetic.
Each JSON line records QGIS version, feature count, operation, seconds,
process peak RSS in MiB and selected method. Timings exclude data preparation,
but peak RSS includes it. No fixed timing thresholds. Each polygon has
1,024 sides. The standalone repeated test processes deferred Qt deletions
between exports to approximate event-loop cleanup. Tight synchronous loops
without that cleanup can grow memory. Desktop behavior requires separate
verification. No application-wide event processing was added to the plugin.
