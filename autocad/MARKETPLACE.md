# Geomatics Toolkit Survey • AutoCAD 2027 Win64

[Download GeomaticsSurvey-2027-RC3.zip](GeomaticsSurvey-2027-RC3.zip?raw=true)

Review build of 1.0.0 from qa/autocad-2027-f1 (6e3cb54). The standalone ZIP is separate.
RC3 preserves the bundle identity and project prism artwork, fixes the 16 px ICO mask
row alignment and adds per-button XAML help. The CHM is unchanged from RC2.
This is an unsigned bundle for review. Check the actual installer separately.

## Rebuild from the repository root

Run `python autocad/build_marketplace.py` then `python -m unittest -v test_autocad_marketplace`.
The builder uses the checked-in Survey.chm. If changing topics, run
`chmcmd Survey.hhp` in autocad/help, extract the CHM with 7-Zip and compare
each HTML file with its source before updating the checked digest.
Keep the tooltip HelpSource in ui/MenuGroup.cui aligned with the installer destination.
The current build targets the exact path below.

## اختبار النسخة قبل إعادة التقديم

1. اقفل AutoCAD. لو عندك نسخة تجريبية منسوخة يدويًا، انقلها مؤقتًا خارج مجلدات الإضافات. لو النسخة مثبّتة ببرنامج تثبيت استخدم طريقة إزالتها الرسمية. تجنب تكرار الحزمة.
2. فك الضغط وانسخ مجلد الحزمة كاملًا بحيث يوجد الملف في
   `C:\Program Files\Autodesk\ApplicationPlugins\GeomaticsSurvey.bundle\PackageContents.xml`.
3. افتح رسمة Model فارغة دون APPLOAD. افتح Geomatics Survey في Plug-ins أو Add-ins.
4. قبل تشغيل أي أمر، حرك المؤشر فوق كل زر وانتظر التلميح ثم اضغط F1 أو Fn+F1. تأكد من ظهور عنوان الصفحة المطابق. جرّب أيضًا الزر الرئيسي بعد تغيير الاختيار. سجّل أي اختلاف بصورة. راجع ظهور شعار المساحة في الأحجام المختلفة.
5. أثناء انتظار التحديد في الأوامر الستة الأولى، اضغط F1 مرة ثانية من داخل الرسم. تحقق من نفس العنوان ثم اضغط Esc. الأمران الأخيران لا ينتظران تحديدًا.

| Button | Expected heading | Hover F1 | Prompt F1 |
|---|---|---|---|
| Area and perimeter | GEOMAREA | Pending | Pending |
| Label XYZ | GEOMCOORD | Pending | Pending |
| Export CSV | GEOMEXPORT | Pending | Pending |
| Coordinate table | GEOMTABLE | Pending | Pending |
| Number parcels | GEOMNUMBER | Pending | Pending |
| Length and azimuth | GEOMBEARING | Pending | Pending |
| Practice drawing | GEOMDEMO | Pending | N/A |
| Help and privacy | GEOMHELP | Pending | N/A |

6. شغّل GEOMDEMO ثم GEOMAREA للمستطيلين. المتوقع مساحة 7200 ومحيط 460. اختبر باقي النتائج والإلغاء وفق [دليل التجربة](SURVEY-AR.md). راجع روابط GEOMHELP.
7. أعد التشغيل وجرّب رسمة جديدة. اختبر الإزالة ثم التثبيت من حزمة المتجر الفعلية وكرر اختبار الشعار والمساعدة. لو ظهر شعار AutoCAD داخل واجهة الإضافة، سجّل موضعه وراجع صور المتجر والمثبت مع المراجع.
8. استكمل نموذج تسجيل الناشر من رسالة Autodesk وأرسل أي بيانات مطلوبة لهم مباشرةً. لا تضع بيانات التسجيل في GitHub.
