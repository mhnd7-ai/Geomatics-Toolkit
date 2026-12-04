# Geomatics Toolkit

AI-assisted educational tools for geomatics students.

## Survey point CSV

Start with [the synthetic sample](examples/survey_points.csv). Use a UTF-8 CSV (with or without BOM) with comma separators and these case-sensitive headings. The optional description may be omitted or left blank.

```csv
point_number,easting,northing,elevation,description
101,777000.125,3456000.5,12.75,Control A
```

Use a projected coordinate system in metres, with X = Easting and Y = Northing. Use metre elevations and a decimal point. Use unique positive point numbers up to 2,147,483,647 and descriptions up to 254 characters. The sample is suitable for testing with EPSG:32635. Supply the input CRS for your real project. The workflow preserves the supplied numeric coordinates and elevations. Apply any required horizontal or vertical conversion before importing. Keep the repository folder structure when downloading the tools.

### QGIS

Open the QGIS Python Console and adapt the two paths below. The importer adds a temporary PointZ layer to the current project. Use **Export → Save Features As…** to keep a GeoPackage copy.

```python
import runpy, sys
from pathlib import Path
repo = Path(r"C:\GIS\Geomatics-Toolkit")
sys.path.insert(0, str(repo))
tool = runpy.run_path(str(repo / "qgis" / "import_survey_points.py"))
layer = tool["load_survey_points"](repo / "examples" / "survey_points.csv", 32635)
iface.setActiveLayer(layer)
iface.zoomToActiveLayer()
```

### ArcGIS Pro

Open the **Python Command Prompt** installed with ArcGIS Pro. From the repository folder run this command against an existing file geodatabase. Add the resulting `SurveyPoints` feature class from Catalog. Choose a fresh feature class name for each import.

```bat
python arcgis_pro/import_survey_points.py examples/survey_points.csv "C:\GIS\Survey.gdb" SurveyPoints --epsg 32635
```

### AutoCAD

From the repository folder, use Python 3.10 or later to generate an XYZ file.

```bat
python survey_points.py autocad examples/survey_points.csv survey_xyz.csv
```

Open a drawing with WCS coordinates and units that match the survey. Use `APPLOAD` to load `autocad/geom-import-xyz.lsp`, run `GEOMIMPORTXYZ`, and choose `survey_xyz.csv`. Use `PTYPE` or Zoom Extents to make the point markers easier to see. The tool creates ordinary POINT objects at the supplied XYZ positions. Point numbers and descriptions are available in the GIS and Civil 3D workflows.

### Civil 3D

From the repository folder, use Python 3.10 or later to generate a headerless point file. Civil 3D descriptions in this workflow must avoid commas or quotes. The exporter writes UTF-8. Check the Civil 3D import preview when using non-ASCII descriptions.

```bat
python survey_points.py civil3d examples/survey_points.csv survey_pnezd.csv
```

In a drawing set to the survey's projected coordinate system and metre units, open **Import Points** and choose **PNEZD (comma delimited)**. Preview the columns in order: point number, northing, easting, elevation, description. Check for point-number conflicts with COGO points already in the drawing.

## Surveying

Use Python 3.10+ and projected coordinates in metres. Area assumes a simple polygon.

```python
from surveying import distance
print(distance((0,0),(3,4))) # 5 metres
```

Run tests with `python -m unittest discover`.

## Coordinate conversion

Install dependencies with `python -m pip install -r requirements.txt`. Example for WGS84 to UTM zone 35N near Alexandria:

```sh
python coordinate_transform.py EPSG:4326 EPSG:32635 29.9 31.2
```

Verify the correct datum and CRS for your project.

## بالعربي

1. نزّل المشروع كامل وافتح ملف المثال `examples/survey_points.csv`. جهّز جدولك بنفس أسماء الأعمدة. استخدم الإحداثيات المسقطة بالمتر: `easting` هو X و`northing` هو Y و`elevation` هو المنسوب.
2. في **QGIS** افتح Python Console، غيّر مسار مجلد المشروع في المثال، واكتب رقم EPSG الصحيح للملف. احفظ الطبقة الناتجة بصيغة GeoPackage لو عايز ترجع لها بعد إغلاق البرنامج.
3. في **ArcGIS Pro** افتح Python Command Prompt واستخدم أمر الاستيراد مع قاعدة بيانات `.gdb` موجودة عندك. هتلاقي طبقة النقاط الجديدة في Catalog.
4. في **AutoCAD** جهّز ملف XYZ بأمر Python، حمّل ملف AutoLISP بـ `APPLOAD` واكتب `GEOMIMPORTXYZ`، ثم اختار الملف.
5. في **Civil 3D** جهّز ملف PNEZD بأمر Python، وبعدها استخدم Import Points واختار **PNEZD (comma delimited)**. راجع ترتيب الأعمدة والوحدات ونظام الإحداثيات قبل الاستيراد.

رقم EPSG في خطوات QGIS وArcGIS Pro يعرّف نظام إحداثيات الملف. لو بياناتك Longitude وLatitude، حوّلها للنظام المسقط المناسب قبل تجهيز جدول النقاط. راجع الإحداثيات والمناسيب قبل الاستخدام المهني.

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
