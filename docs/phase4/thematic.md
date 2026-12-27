# 4C.1 · Thematic planning

Run surveytools:thematic_plan under Global atlas data. Select a completed 4B group's coverage/data.gpkg, a feature layer's data.gpkg or raster/data.tif. Keep the selection, original coverage, layer metadata and complete summary together. Choose a new JSON destination. No network, rendering or edits to the source are required.

Choose an attribute by its exact name and declare its meaning. Unspecified uses geometry only. Category accepts 2–32 distinct nonempty classes. Varying numeric values support graduated symbols. Nonnegative integral counts on polygons or points support proportional symbols. A polygon choropleth requires a rate or density. Check units, denominator, year and data completeness before declaring either. No ratios are inferred. Missing values stay missing. A single value falls back to geometry. Choose a method explicitly to enforce eligibility. A raster uses the recorded product and a full band scan. Elevation products also allow terrain planning.

The thematic/1 JSON records the proposed method, eligible alternatives, exclusions, fields, ranges, provenance and warnings. A matching checksum cannot certify official coverage, licence or an edited receipt. Use trusted exports. Decisions reflect the export snapshot. Regenerate after hierarchy changes. Custom drawings, uncertain links, Z geometries and excluded or invalid vector features require separate review. Run separately per completed group. The live test uses public-domain Natural Earth 110m countries and 10m first-level divisions, one sample per country. Quantitative tests use synthetic attributes only.

البيانات المطلوبة هي ملفات المرحلة 4B مع سجلاتها الأصلية. اختر الحقل ومعناه ومجلدًا لملف الخطة الجديد. التدرج اللوني للمعدلات والكثافات فقط. الناتج خطة تمثيل ولا يتم رسم الخريطة في هذه الخطوة.

## 4C.2 · Render points or categories

Under Global atlas data, run surveytools:thematic_style on a trusted completed 4B data.gpkg. Keep its receipts and coverage in place. Leave FIELD blank for uniform points or supply the exact field name for 2–32 distinct nonempty classes on points, lines or polygons. Text and numeric labels up to 256 characters are supported. Missing values use gray. Select a palette and choose circle, square, triangle or diamond in 1–12 mm for points. Symbols may overlap at small scales.

Choose a fresh output folder. preview.png is a 1400 × 1000 preview in the source CRS with coverage underneath. Load style.qml using Layer Properties → Symbology → Style → Load Style on the same layer to edit symbols. map.json contains labels, counts, colors, credits and warnings. Attribute values can be sensitive. Check rights before sharing. No automatic project changes. The preview has no page layout or printed legend. Cancellation is checked around synchronous drawing.

لرسم النقاط اترك حقل الفئات فارغاً. للتمثيل النوعي اكتب اسم الحقل كما يظهر في الطبقة. افتح ملف النمط على نفس الطبقة لتعديل الألوان والرموز داخل QGIS.

## 4C.3-A · Statistical classification

[Standalone Python API, conventions and limits](classification.md) · [Verification](../qa/phase4c3a/README.md).
This step computes intervals only. The planner still determines field eligibility and the existing category renderer is unchanged.

محرك التصنيف بيحسب حدود الفئات وأعداد القيم من غير رسم. الصفر قيمة صحيحة، والقيم الناقصة بتتسجل لوحدها. استخدم الحدود الأصلية في الحساب، لأن تقريب الأرقام للعرض ممكن يخلي حدّين يبانوا متساويين.

## 4C.3-B · Graduated class membership and legend review

In **Global atlas data → Render points, categories or numeric classes**, choose a trusted 4B vector export, its numeric field and an unused output directory. Leave **Numeric classification** off for the original point/category behavior. Otherwise select one of the [six methods](classification.md) and 2–12 classes. For Manual, supply exactly one fewer interior upper limits separated by English commas, for example 10,20 for three classes. The standard deviation step must be positive. The minimum decimal places setting affects labels only.

Use the saved style on the original layer. Null observations have no symbol. Single-class and empty intervals are explicit. Jenks above 512 distinct observations groups candidate splits and marks every legend entry approximate. The report distinguishes requested and effective classes, original cuts, exact boundary text for consumers without 64-bit integers, counts and warnings. A constant measurement keeps the planner's geometry fallback and gets one clearly labelled interval. The tool does not infer rates or perform normalization.

The native graduated renderer resolves shared endpoints by first match. Keep ranges in ascending order. For large integral fields the QML expression generates small class indices by comparing signs and padded decimal magnitudes, avoiding conversion of adjacent integers to the same double. The displayed legend still uses source units. Edit the symbols rather than the class-index ranges. Regenerate after changing source values or cuts. The export checks membership against the engine on the source snapshot before and after QML reload. These two extra reads increase processing time. [QA evidence](../qa/phase4c3b/README.md).

**التصنيف الرقمي** من مجموعة بيانات الأطلس العالمي، اختار أداة رسم النقاط أو الفئات أو التصنيف الرقمي. اختار حقل رقمي وطريقة التصنيف وعدد الفئات ومجلد جديد. لو اخترت يدوي وعايز ٣ فئات، اكتب مثلًا 10,20. الحد المشترك بيتحسب في الفئة الأولى اللي بتشمله. الخانات العشرية بتزيد تلقائيًا لو رقمين مختلفين ظهروا بنفس الشكل. المفتاح بيوضح الفئات الفاضية والفئة الوحيدة ونتائج جينكس التقريبية. لو الأعداد كبيرة جدًا، النمط بيستخدم أرقام فئات داخلية. راجع الحدود الأصلية في map.json، وغيّر شكل الرمز من غير ما تعيد ترتيب الفئات.
