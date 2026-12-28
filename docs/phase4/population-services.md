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
tool holds polygons and a spatial index in memory. Use the WorldPop option to aggregate
population rasters. The active project is unchanged.

اختر مضلعات مكتملة من مرحلة 4B وحقل السكان، ثم حقل عدد الخدمات أو طبقة
نقاط خدمات بنفس المناطق ونظام الإحداثيات. حدّد الحد الأدنى لكل عشرة آلاف
نسمة ومجلدًا جديدًا. عند حد ٢، منطقتان لهما نفس المعدل ٢ تحققان الحد.
البرتقالي في خريطة التغطية يعني أن المعدل أقل من الحد، والرمادي يعني أن
النتيجة غير معروفة. راجع النقاط على الحدود أو داخل مناطق متداخلة، وتأكد
أن عدد السكان يخص المساحة الفعلية بعد القص. افتح data.gpkg وحمّل style.qml
على نفس الطبقة. مؤشرات التغطية لا تقيس زمن الوصول للخدمة أو قدرتها الاستيعابية.

## 4C.4-A1 · Input safeguards / حماية المدخلات

Prepare polygons from the original source using the updated 4B tool.
Earlier layers without a clipping receipt are refused. Reimporting a
previously clipped file without its history cannot recover the original
extent. Check the source and vintage before use.

The reserved atlas_partial flag follows each polygon through clipping.
A prior 1 remains 1. Touching the study boundary without losing area does
not trigger the flag. Partial polygons keep their measured area and are
marked needs_review. Selected population and service totals on the derived
copy, all five indicators and any derived count are NULL. No allocation by
area is assumed. map.json reports partial_polygons. Review is a subset of
unknown, not an additional coverage category. Point assignment statistics
describe spatial matches before masking. The source file is unchanged.

Both quantity inputs reject primary keys, internal identifiers and common
English and Arabic code names. Names cannot establish statistical meaning.
Use documented numeric totals for the exact polygons and reference year.

أعد تجهيز الطبقات القديمة من المصدر الأصلي. لا يمكن استرجاع حدود ضاعت
قبل الاستيراد. يحتفظ الحقل atlas_partial بعلامة القص الجزئي. تظل مساحة
الجزء معلومة، وتُحجب القيم المختارة والمؤشرات في نسخة النتيجة فقط.
تدخل المناطق التي تحتاج مراجعة ضمن فئة غير معروف. لا تستخدم أكواد
المناطق أو المعرّفات كأعداد. تأكد من معنى الحقل والسنة ونطاق البيانات.

## 4C.4-B · WorldPop population / استخراج السكان

1. Prepare one country's administrative selection with the 4B WorldPop
   count provider (2000–2020). Keep the whole output folder. New exports
   retain intersecting edge cells. Rebuild older crops if edges are missing.
2. In Population and service coverage maps set AREAS to coverage/data.gpkg
   from that run or a 4B polygon layer with exactly the same selection.
   Choose raster/data.tif in WORLDPOP and leave POPULATION blank.
3. For population alone select Population per km² and omit services.
   For rates provide audited matching service points or a count field and
   a positive threshold per 10,000. Use a new output folder.

The total wp_total is an estimate in people. Sum native one-band WGS84
counts, weighting boundary cells by overlap in grid coordinates. This
assumes uniform population within each cell. The output is not rounded.
Density uses WGS84 ellipsoidal polygon area. No reprojection of counts.
Overlapping polygons are evaluated separately. Do not sum overlapping areas.

wp_fraction is the valid grid area fraction (0–1). wp_observed is the
estimate over just the valid portion, NULL when none. NoData may include
water or gaps in national coverage. Do not treat it as zero. Incomplete
coverage withholds wp_total, density and population-based rates and sets
needs_review. Valid zero cells remain zero. Partial 4B polygons can now use
newly measured population and fresh service points. Inherited service totals
still stay masked. map.json retains the year, source URL, input hashes,
credits and diagnostic counts. Cite the relevant WorldPop country product.
Unsupported grids and mismatched selection receipts are refused.

اختر دولة واحدة وسنة من ٢٠٠٠ إلى ٢٠٢٠ في أداة 4B وجهّز WorldPop.
اختر ملف coverage/data.gpkg وملف raster/data.tif من نفس التجهيز
واترك حقل السكان فارغًا. اختر الكثافة السكانية وحدها أو أضف نقاط
الخدمات وحدًا موجبًا لحساب المؤشرات. حقل wp_total تقدير السكان،
وwp_observed يخص الجزء المتاح فقط، وwp_fraction نسبة المساحة ذات البيانات.
يعتمد تقدير الخلية الجزئية على توزيع متساوٍ داخلها. لا تعتبر المناطق
غير المغطاة صفرًا. أعد تجهيز البيانات القديمة إذا نقصت خلايا الحواف.

Choose **WorldPop valid fraction** to map coverage quality instead of density.
This ratio measures the share of the polygon in native grid coordinates
with usable cells, not the fraction of the population observed.
اختر نسبة تغطية بيانات السكان لمعاينة صلاحية البيانات. النسبة تخص مساحة
المنطقة في إحداثيات الشبكة وليست نسبة السكان.

## 4C.4-C · Review duplicate service points / مراجعة تكرار الخدمات

For POINTS, choose MATCH_ID only for a stable identifier within one source
namespace. By default only typed OSM references in osm_ref qualify. A matching
ID, position and attributes (excluding technical row keys) allow one count.
MATCH_NAME and MATCH_CATEGORY override name and category. MATCH_RADIUS defaults
to 25 metres. Nearby candidates and conflicting IDs require review. These
checks cannot infer every real institution or audit aggregated COUNT inputs.

Inspect duplicates.json beside map.json. counted_once counts excluded copies.
All excluded and review row IDs refer to the original point layer. Examples
are limited to 5,000. Affected zones keep population density but service
counts, rates and low coverage flags are NULL. Review the source, prepare a
corrected copy and rerun. The original file stays unchanged.

اختار حقل معرّف ثابت وفريد من مصدر واحد. النسخ المتطابقة بنفس المعرّف
والموقع والصفات تتحسب مرة واحدة. راجع السجلات المشتبه فيها في
duplicates.json وصحح نسخة من المصدر وأعد التشغيل. القيم الفارغة في
المناطق المتأثرة لا تعني انعدام الخدمات. الفحص يخص النقاط فقط.

## 4C.4-D · Additional services to threshold / عجز الخدمات

Select the seventh indicator with either point records or an existing count.
For positive population, svc_target rounds population × threshold / 10,000
up to the next whole service, keeping exact integers unchanged. svc_gap
is the positive shortfall or zero when the target is met. Missing or zero
population leaves both fields NULL. An uncertain count leaves the gap
unknown even when the population supports a target. Density-only runs
omit both fields. The estimate uses the entered threshold and recorded
supply. It cannot establish demand, opening hours, capacity or travel time.
WorldPop estimates near a rounding boundary can change the result by one.

اختار المؤشر السابع لحساب عدد الخدمات الإضافية للوصول إلى الحد المحدد.
لو السكان ١٢ ألف والحد خدمتين لكل ١٠ آلاف، العدد المستهدف ٣ خدمات.
لو الموجود خدمتين فالعجز خدمة واحدة. النتيجة الفارغة تعني تعذّر الحساب.
ده مؤشر تخطيطي مرتبط بالحد المختار واكتمال التسجيل، وليس تقديراً للطلب الفعلي.

### 4C.4-E1 · Threshold precision / دقة الحد

Before rounding up a WorldPop service requirement, snap it to the nearest
positive integer only within eight floating-point steps (ULPs at that integer),
capped at 0.000000001 service. This never snaps to zero. At equality the
reported per-person and per-10,000 rates reflect the exact threshold.
The raw population estimate stays unchanged. Supplied population fields
use strict decimal arithmetic. The service_gap entry in map.json records
the rounding rule. This tolerance covers numerical noise only.

لو تقدير السكان من WorldPop سبّب فرقًا عدديًا ضئيلًا عند حد الخدمة،
بيتضبط الاحتياج قبل التقريب لأعلى. تقدير السكان الأصلي يفضل محفوظ.
القاعدة لا تنطبق على حقل السكان المدخل مباشرة ولا تعالج نقص البيانات.

### 4C.4-E2 · Dense service layers / تكدس نقاط الخدمات

At identical coordinates, records sharing the same matching attributes
reuse one spatial comparison. Each retained source row still contributes
to review counts. Shared identifiers are checked separately, including
distant conflicts. Review examples remain ordered and limited to 5,000.
Distinct matching attributes, distinct nearby locations or many conflicting
versions of one ID can still require quadratic work.

Local Linux QGIS 3.40.6, single runs per packaged version, same synthetic
layers, Processing including output, excluding data preparation. For 1,000
coincident points with no matching fields the time went from 4.876 to 0.170 s
with 499,500 review pairs. For 500 coincident points split between two
categories it went from 1.696 to 0.202 s with 62,250 pairs. For 10,000
dispersed points it went from 0.599 to 0.538 s. Process peak RSS across
the sequence was 232,368 then 233,080 KiB. No measured memory reduction.

تجميع المقارنات للنقاط المتطابقة لا يحذف السجلات المختلفة. يظل العدد
الكامل للأزواج محل المراجعة محفوظاً حتى إذا اقتصر التقرير على عينة من الأمثلة.

E2 also prepares visited polygons once per assignment pass. A local Linux
QGIS 3.40.6 microbenchmark assigned 100,000 unique points (i/100000, 0)
inside a radius-2 circle (500 segments per quadrant) in 0.626 s versus
4.249 s at bb96e83. Both counted 100,000. Single runs, memory layers,
excluding duplicate detection, layer creation and export. Prepared polygons
can use extra memory. Boundary and overlap ties still require review.

تُجهّز حدود كل منطقة عند أول استخدام لتسريع إسناد النقاط. تظل النقاط
على الحدود أو داخل مناطق متداخلة بحاجة إلى مراجعة.

### 4C.4-F · Local census tables / جداول التعداد المحلية

Use audited 4B polygons and select **Census CSV** instead of a population
field or WorldPop. Choose the polygon key (default `code`). Example UTF-8
file with invented values:

```csv
code,population,year,source
001,12500,2020,Example
002,0,2020,Example
```

Supply exactly one integer count per region, one year and one source.
Codes match exactly, including leading zeros. Verify boundary editions,
units and source independently. This is a local import with no provider
authentication or remote lookup. For population density alone omit services.
For service rates or gaps supply points or a count field. Inspect
`census_total` and the `census` entry of map.json (source, year, SHA-256,
key and match count). Clipped totals are withheld. Zero is distinct from
missing and cannot be a rate denominator.

اختر جدول تعداد بصيغة CSV وترميز UTF-8 واترك حقل السكان وملف WorldPop
فارغين. طابق كود كل منطقة حرفيًا بما فيه الأصفار في البداية. استخدم سنة
ومصدرًا واحدًا وتأكد من تطابق إصدار الحدود مع التعداد. المثال افتراضي.
للكثافة وحدها اترك الخدمات فارغة. لا تُستخدم مجاميع المناطق المقصوصة.

### 4C.4-F2 · GHS-POP R2023A

Extract one [JRC GHS-POP](https://human-settlement.emergency.copernicus.eu/ghs_pop2023.php)
V1.0 WGS84 count GeoTIFF. Keep its original name, e.g.
`GHS_POP_E2020_GLOBE_R2023A_4326_30ss_V1_0.tif` (tile suffixes accepted).
Choose **COUNT_GRID**, leave WorldPop, census and the population field
empty. Select metric 1 for density or 5 for valid fraction. Supports 3 and
30 arc-seconds at five-year epochs from 1975 through 2030. 2025 and 2030
are projections. No automatic download, reprojection of the grid, or tile
mosaic. Prefer the global file for regions spanning tiles.

Legacy names wp_total, wp_observed and wp_fraction apply to all grids.
A partial tile or NoData leaves the total unavailable. The observed sum
covers valid cells only. Boundary allocation assumes uniform population
within each native pixel, weighted by overlap in grid coordinates. Check
map.json count_grid for source, epoch and digest. Filename and metadata
validation do not authenticate a local file. Verify provenance separately.

اختر ملف GHS-POP الأصلي بعد فك الضغط واترك مصادر السكان الأخرى فارغة.
استخدم الملف العالمي للمناطق الممتدة عبر بلاطات متعددة. لا يُعامل الجزء
المرصود كتعداد كامل، وقيم 2025 و2030 إسقاطات سكانية.

The [WFP 2025 distribution](https://source.coop/wfp/jrc-ghsl-pop)
uses 12,000 × 12,000 Float64 tiles at 3 arc-seconds, a shifted native
origin and no declared NoData. The reader uses the actual geotransform,
counts zeros and records a warning. No missingness can be inferred from
a zero. For local QA set GHSL_TEST_DIR to the folder containing R6_C21,
R6_C22, R4_C19 or R5_C22 from this distribution. The --world suite attempts
one digest-pinned Alexandria sample and reports network skips explicitly.

### 4C.4-F3 · GPW and official census tables

Use COUNT_GRID for [GPWv4 Population Count, Revision 11](https://data.nasa.gov/dataset/gridded-population-of-the-world-version-4-gpwv4-population-count-revision-11)
at 30 arc-seconds, 2000–2020 every five years. Example:
`gpw_v4_population_count_rev11_2020_30_sec.tif`. Use original unadjusted
counts with a declared negative NoData value, never density or UN-adjusted
totals. Local headers are checked but the product cannot be authenticated
from the filename.

The CENSUS input also accepts the unchanged [US Census Bureau national file](https://www2.census.gov/programs-surveys/popest/datasets/2010-2019/national/totals/nst-est2019-alldata.csv).
Choose STATEFP, STATEFP10 or STATE_FIPS as the key on matching state polygons,
stored as two-digit text. Only the pinned file may have extra states.
The adapter reads SUMLEV 040 and CENSUS2010POP, not the annual estimates.
Verify boundary year. For QA set US_CENSUS_2010 to the downloaded file.
Other jurisdictions can use the four-column CSV workflow.

استخدم ملف GPW لأعداد السكان غير المعدلة بدقة 30 ثانية قوسية.
يدعم حقل التعداد أيضًا ملف الولايات الأمريكي الأصلي الموضح أعلاه.
اختر كود الولاية النصي من رقمين. القراءة من تعداد 2010 وليست من التقديرات السنوية.

### 4C.4-F3.1 · Online windows, mosaics and Egypt

Choose exactly one population input. With POP_SOURCE set to local (default)
use TILES for a folder of 1–64 original .tif files of the same count product,
epoch, resolution and NoData convention. Overlap and subpixel shifts fail.
A virtual mosaic preserves native cells. Holes remain unknown. Alternatively
choose an online source and leave the local inputs empty.

- GHSL requests up to eight WFP 2025 projected 3ss tiles covering the layer
  extent. GPW requests the NASA Earthdata GPWv4.11 **2015 UN WPP adjusted**
  2020 count image at 30ss with nearest-neighbour sampling. This differs from
  local unadjusted GPW. GPW requests are limited to 15,000 × 4,100 and 32M
  cells north of 60°S. Transfers are temporary (384 MiB/file, 1 GiB total).
  The provider receives tile IDs or the snapped bounding box. No point
  records are sent. map.json records requests, hashes and grid metadata.
- CAPMAS is an offline snapshot of [2017 final census counts](https://capmas.gov.eg/pdf/new_Pdf/201992611026_pop_e.pdf#page=21)
  for all 27 governorates (94,798,827). Use one Egyptian governorate per row
  and REGION_KEY pointing to ISO 3166-2 codes such as EG-ALX. No district
  estimates or current projections. Check the boundary vintage.

اختر مصدرًا واحدًا فقط. التحميل يرسل حدود النطاق أو أرقام البلاطات، ولا يرسل
نقاط الخدمات. خيار GPW المباشر معدّل وفق تقديرات الأمم المتحدة. للتجميع
اختر مجلد ملفات متوافقة دون تداخل. خيار الجهاز المركزي يعتمد نتائج تعداد
2017 للمحافظات، ويحتاج كود المحافظة مثل EG-ALX.

### 4C.4-F4 · Prepare Earth Engine GPW exports

In QGIS Processing use **Prepare Earth Engine GPW export**
(`surveytools:earth_engine_gpw`). Choose audited 4B polygons, a five-year
epoch between 2000 and 2020 and a fresh folder. Inspect task.json and
export.js. The JavaScript contains the snapped WGS84 bounding rectangle,
not polygon attributes or service locations. It is generated offline.
Review the extent before using the [Code Editor](https://code.earthengine.google.com/)
with your authorized Earth Engine project. Run the script, then review
and start the proposed task in Tasks. Download the Drive GeoTIFF, keeping
its filename, and choose COUNT_GRID in Population and service coverage maps.
Use the same boundaries. No account, credential or task submission is
handled by the plugin. The manifest records preparation only.

The [unadjusted count collection](https://developers.google.com/earth-engine/datasets/catalog/CIESIN_GPWv411_GPW_Population_Count)
is exported using its native projection and affine transform. Missing
values use -9999. The plugin checks returned grid metadata but cannot
authenticate a local file or guarantee the cloud job ran. No live cloud
task was submitted during development.

اختر «تجهيز تصدير GPW من Earth Engine» وحدد المناطق والسنة ومجلدًا جديدًا.
راجع نطاق التصدير في export.js قبل تشغيله في محرر Google Earth Engine.
ابدأ المهمة من Tasks ثم أعد استيراد ملف Drive بنفس اسمه في COUNT_GRID.
الإضافة لا تسجّل الدخول ولا ترفع أي بيانات تلقائيًا.

### 4C.4-F4.1 · Direct Earth Engine export and monitoring

**Earth Engine GPW to Drive and task monitor** (`surveytools:earth_engine_cloud`)
requires the optional [earthengine-api](https://developers.google.com/earth-engine/guides/python_install)
package in the QGIS Python environment. Other workflows, including offline
script preparation, work without it. Use a [registered Cloud project](https://developers.google.com/earth-engine/guides/auth)
with Earth Engine enabled, authorized access and Drive export permissions.

1. Enter your project ID and choose Google sign-in on the desktop. Complete
   OAuth in the browser on the same machine. The SDK manages credentials.
   Never put secrets in the project field. Check connection uses existing
   credentials without starting an export.
2. Select Submit, audited 4B polygons, a GPW year and a new output folder.
   The SDK submits one unadjusted GPW count export to Google Drive. Google
   receives the snapped rectangle and year. Local features and service
   records stay on the machine. The local export.js is for inspection only.
   Running it separately would create another job.
3. The tool checks the task every ten seconds while running, up to the
   selected wait budget (default 600 seconds, zero checks once). Inspect
   status.json for task_id and state. The SDK can spend additional time in
   network calls. A finished local process does not imply a completed job.
4. To continue after a timeout, cancellation or status outage, choose Monitor
   existing ID with the same project, task ID and a fresh folder. This never
   submits. Local cancellation stops polling only. To cancel the cloud task
   use Google Earth Engine Tasks. For SUBMITTING or SUBMISSION_UNCONFIRMED,
   check Tasks before retrying and recover the ID there.
5. After COMPLETED, download the matching GeoTIFF from Drive and use COUNT_GRID.
   Drive retrieval is manual. Keep the expected filename and verify the region
   when multiple exports share a year.

اختر «تصدير GPW ومتابعة مهام Earth Engine» وسجّل الدخول من المتصفح على
الجهاز نفسه. أدخل معرّف مشروع Google Cloud فقط. اختر الإرسال وحدد السنة
والمناطق ومجلدًا جديدًا. راجع حالة المهمة في status.json واستأنف برقم المهمة
في مجلد جديد. إيقاف المتابعة لا يلغي التصدير السحابي. عند عدم تأكيد الإرسال
راجع قائمة مهام Google قبل إعادة المحاولة. بعد الاكتمال نزّل الملف من Drive
واستورده بنفس اسمه.

### 4C.4-F4.2 · Download and load a completed GPW export

Enable **Download and load GPW after completion** when submitting a new
Earth Engine task. The default remains manual. Enable Google Drive API
in the project and use a Google account with Drive read and export access.
The client uses the existing SDK authorization. A successful SRTM read
does not verify Drive permissions.

This option gives the remote filename a random suffix. On completion the
tool looks for one owned, untrashed matching file. It checks the Drive
SHA-256, size (600 MiB limit), native WGS84 grid, bounds, NoData and counts
before publishing the GeoTIFF under its standard COUNT_GRID name. QGIS
Desktop schedules the raster for loading when a project is attached.
Headless callers use GRID. The tool never deletes the Drive copy.

If monitoring stops or Drive is slow, choose Monitor existing ID, enter
the project and task ID, check Download, select the **original task.json**
and use a new folder. Do not submit again. A completed export and a verified
local download are separate states. Check the download entry in status.json.
Older tasks and split exports require manual retrieval.

فعّل خيار التنزيل عند إرسال مهمة جديدة. للاستئناف اختر المتابعة برقم المهمة
والمشروع نفسه، وحدد ملف task.json الأصلي مع مجلد جديد وفعّل التنزيل.
ظهور COMPLETED يعني انتهاء التصدير فقط. تأكد من وجود download في status.json
للتحقق من نجاح التنزيل. تظل نسخة Drive محفوظة.

### 4C.4-F5 · Compare population counts by year

Use surveytools:population_accuracy with [this example](../qa/phase4c4f5/README.md).
UTF-8 CSV columns in order: code,year,official,worldpop,ghsl,gpw.
Supply one row per region and year, one geographic level per analysis, and
one consistent product per column. Use full counts on matching boundaries.
Leave missing and partial totals blank. Zero is a valid observation.
The tool cannot verify boundary vintage or source independence from a CSV.

accuracy.json groups by year. Differences and bias are model minus reference
(or second minus first). MAE and RMSE are in people. MAPE averages absolute
percentage errors for positive references only. WAPE divides total absolute
error by total reference population. Each comparison reports its sample size.
Compare model performance using common_sample only. Empty groups have n=0.
Model-to-model differences measure agreement, not truth.

اختر جدولًا لنفس المستوى الإداري والحدود. اترك الإجماليات الناقصة فارغة.
قارن النماذج على العينة المشتركة فقط. لا تقارن نسب الخطأ لسنوات أو مناطق مختلفة.

### F5.1 · Coverage-aware comparison

For partial sums use the [extended table](../qa/phase4c4f5/matched2020.csv).
Append worldpop_coverage,ghsl_coverage,gpw_coverage to the original header.
Enter the observed sum with its valid area fraction in (0,1], or leave both
blank. Use 1 only for confirmed complete totals. Keep one boundary edition
and administrative level per file. Years are never interpolated or pooled.
Only complete counts enter strict scores. common_pairs uses exactly the
same four-way sample for each pair. masked_as_zero_scenario reports a
separate hypothetical comparison on rows with all four observations.
absolute_error_lower_bounds allows nonnegative additions to partial sums.
These minima are not estimates or confidence intervals.

### F5.5 · Review two boundary editions

In Compare population counts by year, supply the census-aligned table as
TABLE and the previous estimates as BASELINE. Use identical region codes,
years, model editions and official counts. Check any splits or mergers
before running. The tool verifies keys and counts, not legal equivalence.
Read boundary_review.by_source for comparisons of each model using only
complete cases on both editions. Use boundary_review.common_sample for
comparisons requiring all three models on both editions.
See the [Mexico City example](../qa/phase4c4f55/README.md).
