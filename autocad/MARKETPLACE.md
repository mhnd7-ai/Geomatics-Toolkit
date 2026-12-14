# Geomatics Toolkit Survey · 2027 release candidate

[Download RC1](GeomaticsSurvey-2027-RC1.zip?raw=true) · [Publisher portal](https://apps.autodesk.com/en/MyUploads)

## اختبار الحزمة قبل التقديم

هذه الحزمة مخصصة لتجربة AutoCAD 2027 على Windows 64-bit. تأكد من الإصدار بأمر ABOUT. اقفل البرنامج وفك ضغط الملف وانسخ مجلد GeomaticsSurvey.bundle كاملًا داخل `%APPDATA%\\Autodesk\\ApplicationPlugins` إذا لم توجد نسخة بنفس الاسم. افتح البرنامج بدون تحميل ملف LSP يدويًا. حافظ على إعدادات الأمان الحالية. لو ظهر تحذير غير متوقع توقف وسجّل الرسالة.

1. افتح رسمة فاضية وتأكد من ظهور Geomatics Survey في تبويب Plug-ins أو Add-ins. جرّب Help and privacy ثم GEOMDEMO.
2. اتبع [دليل الاختبار](SURVEY-AR.md) من القائمة، وراجع النتائج في رسمة ثانية بعد إعادة التشغيل. تأكد من ترتيب البادئة وافتح ملف CSV في محرر نصوص.
3. التقط صورًا واضحة للقائمة والجدول والأبعاد باستخدام بيانات التجربة فقط. للتراجع اقفل البرنامج وانقل مجلد الحزمة المضاف خارج ApplicationPlugins وتأكد بعد التشغيل أن القائمة اختفت.
4. لا ترفع الحزمة للمراجعة قبل تأكيد نجاح التثبيت والتشغيل وإزالة الحزمة.

## Listing draft

**Geomatics Toolkit Survey** · Free · Mohanad Reda Ebead · 1.0.0 · English · Windows 64-bit · AutoCAD 2027 target, verification pending

Measure parcels, label XYZ coordinates and export survey data from model space.

Select lightweight polylines to report individual and total areas and perimeters. Label points or vertices with WCS coordinates, create a drawing table, or export a CSV. Number points and closed parcels with a prefix. Annotate straight segments with horizontal lengths and clockwise azimuths from drawing north. Start with GEOMDEMO in an empty drawing. Use GEOMHELP for command names and privacy information.

[Privacy policy](https://github.com/mhnd7-ai/Geomatics-Toolkit/blob/main/autocad/PRIVACY.md) · [Support](https://github.com/mhnd7-ai/Geomatics-Toolkit/issues)

Limitations include static labels, overlapping parcels counted separately, and skipped arc segments for azimuths. Use simple boundaries. See Contents/Help.html and Contents/logo.png inside the bundle.
