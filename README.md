# Geomatics-Toolkit

Open-source toolkit for Geomatics, GIS, spatial analysis, surveying, and geospatial automation using Python, QGIS, ArcGIS Pro, Civil 3D, and AutoCAD.

| Application | Tool | Result |
| --- | --- | --- |
| QGIS | [PyQGIS importer](qgis/import_survey_points.py) | 3D point layer with point numbers, elevations and descriptions |
| ArcGIS Pro | [ArcPy importer](arcgis_pro/import_survey_points.py) | 3D point feature class in a file geodatabase |
| AutoCAD | [AutoLISP importer](autocad/geom-import-xyz.lsp) | WCS point objects from an XYZ file |
| Civil 3D | [Python exporter](survey_points.py) | PNEZD file for importing COGO points |

Start with the [Arabic and English setup guide](USAGE.md) and the [synthetic survey CSV](examples/survey_points.csv). The toolkit also includes [planar surveying calculations](surveying.py), [coordinate conversion](coordinate_transform.py), [point counts by polygon in QGIS](qgis/count_points.py), and the [AutoCAD distance command](autocad/geom-distance.lsp).

## تجهيز اللوحات وتصدير الخرائط

- **AutoCAD وCivil 3D** — نزّل المشروع وفك الضغط، وافتح الـLayout اللي فيه إطار اللوحة والـviewports وإعداد الطباعة المطلوب. حمّل [geom-sheets.lsp](autocad/geom-sheets.lsp) بأمر `APPLOAD`، وبعدها شغّل `GEOMSHEETS`. لو اخترت البداية 7 وعدد النسخ 3، هتلاقي تبويبات `S-007` و`S-008` و`S-009`. لو أي اسم مستخدم، الأمر بيوقف قبل أول نسخة. بعد النسخ اضبط منظر كل viewport وحدّث بيانات الكارتوش لكل لوحة. الترقيم بيخص اسم التبويب.
- **QGIS وArcGIS Pro** — افتح مشروع فيه Print Layouts أو Layouts جاهزة. الكود التالي بيصدّر كل لوحة عادية كملف PDF مستقل ويحط الملفات في مجلد جديد عند كل تشغيل. الأطالس وMap Series المفعّلة بيتخطّاها مع طباعة أسمائها. لو تصدير لوحة فشل، الرسالة بتحدد اللوحة والمجلد، والملفات المكتملة بتفضل موجودة.

شغّل السطور دي من Python Console في QGIS أو Python Window في ArcGIS Pro. عدّل مسار المشروع ومجلد التسليم، واختار اسم البرنامج في السطر المشار إليه.

```python
from pathlib import Path
import runpy, sys
repo = Path(r"C:\GIS\Geomatics-Toolkit")
app = "qgis"  # Use "arcgis_pro" in ArcGIS Pro
sys.path.insert(0, str(repo))
tool = runpy.run_path(str(repo / app / "export_layouts.py"))
print(tool["export_layouts"](r"C:\GIS\Deliverables"))
```

استخدم Python 3.8 أو أحدث لأدوات التصدير. رقم الملف بيعكس ترتيب أسماء اللوحات أبجديًا.
