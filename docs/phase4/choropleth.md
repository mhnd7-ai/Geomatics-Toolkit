# Numeric polygons · خرائط التدرج المساحي

In Thematic Style choose an audited 4B polygon layer, a **precomputed**
field and a numeric classification. Paste this into CHOROPLETH, adapting
the source, units and base to your data.

اختر طبقة مضلعات من مخرجات 4B وحقلًا محسوبًا مسبقًا وطريقة تصنيف.
غيّر المصدر والوحدة والمقام حسب بياناتك. المثال افتراضي.

```json
{"role":"rate","signed":true,"unit":"annual change per 1000","denominator":1000,
 "credit":"Example only","palette":"Blue-Orange","midpoint":0,"zero":"#ffee00",
 "missing":"#bdbdbd","outline":"#444444","width":0.2,"opacity":1,"reverse":false}
```

Use rate, ratio, density or percentage. For percentage specify scale 1 or 100.
Values and labels remain in input units. Denominator is a positive numeric
base or the name of a positive numeric field for each nonmissing observation.
No division or imputation occurs. Only rate and ratio allow signed:true.
The declaration is the author's responsibility. Name checks catch common ID
and count fields but cannot establish meaning or verify the actual formula.

النسبة المئوية تتطلب scale بقيمة 1 أو 100 حسب البيانات. لا يحسب البرنامج
النسبة ولا يغيّر وحدتها. المقام رقم موجب أو اسم حقل رقمي موجب. تأكد من صحة
المؤشر قبل استخدامه. لا تستخدم أعدادًا خامًا أو أكوادًا. الصفر قيمة حقيقية
والبيانات المفقودة لها لون مستقل.

Sequential RGB stops (sampled approximations) include Blues, Greens, Oranges,
Purples, Viridis and Cividis. Blue-Red, Purple-Green, Brown-Blue and Blue-Orange
use an interior midpoint (default zero). Breaks are unchanged. An interval
straddling that point uses the neutral color. A cut exactly at the point
belongs to the lower interval. Choose manual cuts for exact control.
Override colors with a list of 2–12 hex stops (odd for diverging), width
in mm (0 disables outline), opacity in (0,1], labels with one string per
effective class. auto_classes:true requests ceil(1+log2(feature count))
clamped to 2–12. Manual cuts determine their own count.

The PNG is a map preview. Use the editable categorized CASE style.qml on
the original layer only. map.json carries source metadata, settings and
hashes. classification.json and statistics.json include real zeros.
legend.json counts reflect the optional zero override after classification.
Retain the original data credits and review licenses before publication.
