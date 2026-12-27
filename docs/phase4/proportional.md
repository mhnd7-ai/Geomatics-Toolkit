# Proportional circles · الدوائر النسبية

In Thematic Style, select an audited 4B single-point or polygon layer and a
varying nonnegative integer count field. Enable PROPORTIONAL, choose circle,
set maximum diameter (1–12 mm), leave numeric classification off and
CHOROPLETH blank. The field declaration is yours to verify. IDs, rates and
densities are inappropriate. The tool does not aggregate duplicate records.

اختر حقل أعداد صحيحة غير سالبة وفعّل الدوائر النسبية. حدد أكبر قطر بالملليمتر
واترك التصنيف مغلقًا وإعدادات التدرج المساحي فارغة. الصفر معيّن برتقالي
والقيمة المفقودة مربع رمادي. استخدم نفس الطبقة الأصلية عند تحميل ملف النمط.

Positive diameter = maximum diameter × sqrt(count / layer maximum).
The area represents the count. Orange diamonds indicate zero, gray squares
indicate missing values. Polygon symbols use one point on surface per feature.
Multipart points are refused. Symbols may overlap or become smaller than a
pixel. Different layer maxima give different scales. Compare map.json scale
before comparing maps. legend.json counts features by symbol type.
Load style.qml on the original layer. preview.png is a preview, not a print layout.
