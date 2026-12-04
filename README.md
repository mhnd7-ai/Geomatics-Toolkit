# Geomatics Toolkit

**Practical GIS, CAD and surveying automation for students and geospatial professionals.**

[![MIT license](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE) [![Python](https://img.shields.io/badge/Python-3.10%2B-blue)](https://www.python.org/) [![Tests](https://github.com/mhnd7-ai/Geomatics-Toolkit/actions/workflows/tests.yml/badge.svg)](https://github.com/mhnd7-ai/Geomatics-Toolkit/actions/workflows/tests.yml)

Turn survey CSVs into GIS layers and CAD point files, check repeat surveys, calculate planar measurements, and automate map delivery. Start with synthetic data before using real survey records.

## Quick start

1. [Download the toolkit](https://github.com/mhnd7-ai/Geomatics-Toolkit/archive/refs/heads/main.zip) and extract it.
2. Install Python 3.10+ and run these commands from the extracted directory:

```sh
python -m pip install -r requirements.txt
python -m unittest discover
python survey_points.py civil3d examples/survey_points.csv survey_pnezd.csv
````

3. Follow the [English and Arabic usage guide](USAGE.md) for your application.

**Status:** Early development. Desktop GIS/CAD integrations require testing in the corresponding applications. Verify coordinate systems, units and tolerances independently before professional use.

## Available tools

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

## Repeat-survey check

Compare two survey CSVs by point number before handing over GIS or CAD data.
Use the [survey CSV format](USAGE.md) and the same projected CRS, vertical datum and metre units for both visits.

```sh
python compare_surveys.py baseline.csv revisit.csv changes.csv --horizontal 0.03 --vertical 0.02
```

The new report lists signed easting, northing and elevation differences (revisit minus baseline) and horizontal displacement. A matched point is marked `review` if either tolerance is exceeded. Unmatched IDs appear as `new` or `missing`. An existing report is preserved. The example tolerances are illustrative. Open the output in a spreadsheet or join it to a GIS layer using `point_number`.

بالعربي: قارن رفعتين بنفس أرقام النقط ونظام الإحداثيات ومرجع المناسيب. حدّد السماحية الأفقية والرأسية بالمتر حسب مواصفات المشروع، وراجع النقط المتغيّرة أو الجديدة أو الناقصة في جدول الناتج.

## Contributing

Found a bug or have a workflow idea? Read [CONTRIBUTING.md](CONTRIBUTING.md) and [open an issue](https://github.com/mhnd7-ai/Geomatics-Toolkit/issues/new). If the toolkit helps you, consider starring the repository.
