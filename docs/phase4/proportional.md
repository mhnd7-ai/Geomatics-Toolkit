# Proportional circles · الدوائر النسبية

In Thematic Style, select an audited 4B single-point or polygon layer and a
varying nonnegative integer count field. Enable PROPORTIONAL, choose circle,
set maximum diameter (1–12 mm), leave numeric classification off and
CHOROPLETH blank. The field declaration is yours to verify. IDs, rates and
densities are inappropriate. The tool does not aggregate duplicate records.

اختر حقل أعداد صحيحة غير سالبة وفعّل الدوائر النسبية. حدد أكبر قطر بالملليمتر
واترك التصنيف مغلقًا وإعدادات التدرج المساحي فارغة. الصفر معيّن برتقالي
والقيمة المفقودة مربع رمادي. استخدم نفس الطبقة الأصلية عند تحميل ملف النمط.

## Scale and visibility

Leave **Shared maximum count** (`REFERENCE_MAX`) blank to use the layer
maximum. For comparisons use the same reference, **SIZE** and **MIN_DIAMETER**
on all maps. The reference must be finite, positive and at least the largest
count in each layer. A smaller reference stops the export. For example,
SIZE 12 mm with a reference of 9,000,000 gives 4 mm for 1,000,000 on both maps.

Positive diameter in mm is SIZE × √(count / maximum). The default minimum
is zero, preserving proportional area. At 120 dpi, 1 pixel is about 0.212 mm.
To enlarge tiny positive symbols, set **Minimum positive diameter** in mm
up to SIZE. Enlarged areas overstate the relative count. Asterisks mark
adjusted examples in the key. Zero uses an orange diamond and missing data
a gray square. Polygons get one native surface point, even with multiple parts.

Inspect Processing warnings and `map.json` → `scale` and `visibility`.
The preview uses 1400 × 1000 pixels at 120 dpi. Counts include subpixel
circles before and after the floor, adjusted circles, and distinct positive
features overlapping another positive circle. Mere tangency, antialiasing
and the zero and missing markers are excluded. Coordinates stay fixed.
Try a smaller SIZE if overlap impairs readability.

`legend.json` retains the three symbol categories and their frequencies.
The positive entry includes the scale and example values with diameters.
Compare `legend.png` with `preview.png` at the same magnification. The key
shows reference examples, which need not occur in the data. Load the editable
`style.qml` on the original layer. Changing extent or DPI can change overlap
and visibility. Regenerate diagnostics for a new preview.

## المقياس ووضوح الرموز

سيب خانة أكبر عدد مشترك فاضية عشان تستخدم أكبر قيمة في الطبقة. لو بتقارن
خريطتين اختار نفس القيمة المرجعية ونفس أكبر قطر ونفس أقل قطر في الاتنين.
لو القيمة المرجعية أقل من أي عدد، التصدير هيتوقف. مثلًا مع مرجع ٩ ملايين
وأكبر قطر ١٢ مم، المليون بيظهر بدائرة قطرها ٤ مم.

الحد الأدنى الافتراضي صفر عشان مساحة الدائرة تفضل متناسبة مع العدد.
لو زوّدت الحد الأدنى، الدواير الصغيرة هتظهر أكبر من نسبتها الحقيقية.
النجمة بتوضح الأمثلة اللي اتكبّرت في المفتاح. راجع التحذيرات وقسم
`visibility` في `map.json` عشان تعرف عدد الدواير الأصغر من بكسل قبل
وبعد التعديل وعدد المعالم المتداخلة. بنحسب كل دائرة موجبة متداخلة مرة
واحدة، من غير ما نحرّكها أو نحذفها. التلامس لوحده والصفر والبيانات الناقصة
خارج حساب التداخل. جرّب تصغّر أكبر قطر لو التداخل صعّب القراءة.

قارن `legend.png` و`preview.png` بنفس التكبير. أمثلة المفتاح بتشرح
المقياس ومش شرط تكون أعداد موجودة في البيانات. هتلاقي الأقطار في
`legend.json`. التداخل محسوب للمعاينة الحالية وممكن يتغيّر مع التكبير.
