# Geomatics Toolkit Survey 1.0.0

14 December 2026 · Mohanad Reda Ebead · Windows · MIT

## ست أدوات للمساحة داخل AutoCAD

من نفس حدود قطعة الأرض، تقدر تحسب المساحة والمحيط، وتكتب الإحداثيات على الرسم، وتحوّلها لجدول أو ملف CSV. أطلقنا الأدوات الستة مجانًا في ملف AutoLISP واحد.

[تحميل الحزمة](Geomatics-Survey-1.0.0.zip?raw=true) · [دليل التجربة](SURVEY-AR.md) · [صور الاختبارات](Geomatics_Toolkit_AutoCAD_Test_Evidence.pdf)

بعد فك الضغط، افتح رسمة فاضية في تبويب Model وحمّل ملف `geom-survey.lsp` بأمر `APPLOAD`. اكتب `GEOMDEMO` ثم `GEOMAREA` واختر المستطيلين. هتلاقي إجمالي المساحة 7200 وحدة مربعة ومجموع المحيطين 460 وحدة رسم.

## Six survey commands for AutoCAD

Download the [free ZIP](Geomatics-Survey-1.0.0.zip?raw=true) and extract it. Use AutoCAD for Windows with AutoLISP and ActiveX. Load `geom-survey.lsp` with `APPLOAD` in an empty Model tab. Run `GEOMDEMO` for two practice parcels. Select the larger one for a four-row coordinate export.

| Command | الوظيفة | Result |
| --- | --- | --- |
| GEOMAREA | المساحة والمحيط | Individual and summed closed boundary measurements |
| GEOMCOORD | كتابة الإحداثيات | WCS XYZ labels at points and vertices |
| GEOMTABLE | جدول الإحداثيات | Native drawing table with ID, X, Y and Z |
| GEOMEXPORT | تصدير الإحداثيات | Comma-separated coordinate file |
| GEOMNUMBER | ترقيم النقاط والقطع | Sequential labels with an optional prefix |
| GEOMBEARING | أطوال الأضلاع والانحرافات | Horizontal lengths and clockwise azimuths from drawing north for straight segments |

[Manual test evidence](Geomatics_Toolkit_AutoCAD_Test_Evidence.pdf) · [Privacy](PRIVACY.md) · [Report an issue](https://github.com/mhnd7-ai/Geomatics-Toolkit/issues)

This version identifies the standalone AutoCAD survey download. The QGIS plugin has independent versioning. Autodesk Marketplace approval is separate.
