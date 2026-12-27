# 4C.4 · Population and services / السكان والخدمات

Run **Global atlas data → Population and service coverage maps**
(`surveytools:population_services`). Use a completed 4B polygon data.gpkg
with a numeric population field. Use either an existing numeric count field
or an audited 4B single-point data.gpkg with matching selection and CRS.
Use one service type and reference period per run. A point represents one
service. Review duplicates and source completeness before counting.

Enter a positive minimum per 10,000 people. For example, with a minimum
of 2, two services in a population of 10,000 meet the threshold. A zero
service count with positive population is low. This screening measure
does not measure travel time, capacity, or actual access.

Select one indicator per preview. Open data.gpkg in QGIS and load style.qml
on that layer. Keep preview.png and map.json with the layer for the legend,
source credits, threshold, assignment diagnostics and file hashes.
Numeric maps use up to five quantile classes. Gray means unknown.
Use a fresh output directory for each export.

| Field | Definition |
| --- | --- |
| area_km2 | Ellipsoidal area on WGS84 |
| pop_km2 | Population divided by area |
| service_count | Derived point count when using points, otherwise use the supplied field |
| svc_km2 | Services divided by area |
| svc_capita, svc_10k | Services per person and per 10,000 people |
| low_cover | 1 below threshold, 0 at or above, NULL if unknown |
| needs_review | 1 for regions affected by a boundary or multiple matches |

Population can be a nonnegative estimate. Service counts must be whole and
nonnegative. Missing inputs propagate only to dependent indicators. Zero
population has zero density and no per-person rates. Ambiguous points
invalidate service counts in every affected region. Outside points are
reported separately. Totals must describe the actual exported polygons.
Clipping regions does not apportion population or counts. Use complete
regions and verify the denominator, year and licensing yourself. The
tool holds polygons and a spatial index in memory. It does not aggregate
population rasters or modify the active project.

اختر مضلعات مكتملة من مرحلة 4B وحقل السكان، ثم حقل عدد الخدمات أو طبقة
نقاط خدمات بنفس المناطق ونظام الإحداثيات. حدّد الحد الأدنى لكل عشرة آلاف
نسمة ومجلدًا جديدًا. عند حد ٢، منطقتان لهما نفس المعدل ٢ تحققان الحد.
البرتقالي في خريطة التغطية يعني أن المعدل أقل من الحد، والرمادي يعني أن
النتيجة غير معروفة. راجع النقاط على الحدود أو داخل مناطق متداخلة، وتأكد
أن عدد السكان يخص المساحة الفعلية بعد القص. افتح data.gpkg وحمّل style.qml
على نفس الطبقة. مؤشرات التغطية لا تقيس زمن الوصول للخدمة أو قدرتها الاستيعابية.
