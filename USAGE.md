# Geomatics Toolkit

[Global Atlas Generator](docs/phase4/phase4b-user-guide-en.md) · [مولد الأطلس العالمي](docs/phase4/phase4b-user-guide-ar.md) · [Screenshots](docs/qa/phase4b/screenshot-gallery.md)

[Global atlas data, 1.10.0 | شرح بيانات الأطلس](docs/phase4/architecture.md) · [offline operation](docs/phase4/offline-cache.md). Review the source terms before distributing outputs.

[QGIS 1.8.1 experimental guide | تشغيل الباني والأطلس والتقارير](docs/phase3d.md) · [اختبار لابتوب ويندوز](docs/qa/v1.8.1/final-acceptance-ar.md)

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

## Three-point resection

Open **Three-point resection → Run → Load worked example**. Each row pairs one known point with its horizontal circle reading at the unknown station. Use the same instrument zero for all three sights and one planar coordinate system. Readings increase clockwise and are entered in decimal degrees.

| Control | Easting | Northing | Direction |
| --- | ---: | ---: | ---: |
| A | 1000 | 1100 | 330° |
| B | 1100 | 1000 | 60° |
| C | 900 | 900 | 195° |

Click OK. The station is **E 1000, N 1000**, in the input coordinate units. Adding its **30° orientation** to each reading gives grid azimuths of 0°, 90° and 225°. The report shows how the two observed angle differences locate the station. Three controls give an exact angle-only solution. An independent sight is needed to assess field accuracy. The calculator flags coincident or collinear controls and poorly intersecting angle circles, including the danger-circle configuration.

## Compare elevations at a map point

1. Obtain overlapping elevation tiles for your study area. Two free products are [SRTMGL1](https://doi.org/10.5067/MEaSUREs/SRTM/SRTMGL1.003) and [NASADEM HGT](https://doi.org/10.5067/MEaSUREs/NASADEM/NASADEM_HGT.001). Use the elevation band and check the vertical reference in the product metadata.
2. Load both rasters into QGIS and zoom the main map to the study area. Open **Compare two DEMs**, choose the A and B layers and click the location in the preview of A.
3. Confirm that both elevation bands use metres and the same vertical datum. The tool transforms the horizontal sampling position into each raster's CRS. It samples each raster at its native resolution. It does not convert vertical datums.
4. Click OK. For A = 35 m and B = 42 m the displayed difference is **+7 m**. Inspect the new map point for both source names and elevations. Save the temporary layer to keep it. A void or a point outside either raster produces a message instead of a difference.

**بالعربي** — لحساب المحطة اختر **التقاطع العكسي بثلاث نقاط**، وأدخل إحداثيات نقاط الضبط وقراءات الدائرة الأفقية بنفس الصفر، ثم اضغط موافق لعرض الخطوات. لمقارنة الارتفاعات افتح النموذجين في QGIS وكبّر منطقة الدراسة، ثم اختر **مقارنة نموذجي ارتفاعات** وحدّد موقعًا بالنقر. الفرق الموجب يعني أن النموذج B أعلى من A عند النقطة المختارة.

## Repeat surveys and closed traverses

[Run a repeat survey as a Python workflow | تشغيل مقارنة رفعتين تلقائيًا](docs/workflow.md)

**مقارنة رفعتين مساحيتين** — اختَر ملف الرفع القديم ثم الجديد وحدّد نظام الإحداثيات المسقط بالمتر. لازم يكون مرجع المناسيب واحدًا في الملفين. حدود السماح الأفقية والرأسية قابلة للتغيير. افتح جدول صفات طبقة النقط لقراءة الفروق (الجديد ناقص القديم).

Try [the earlier survey](examples/survey_points.csv) and [the revisit](examples/revisit_points.csv) with EPSG:32635, horizontal tolerance 0.03 m and vertical tolerance 0.02 m. Point 101 is exactly at the vertical limit and stays green. Point 102 is red (+0.04 m), 103 is missing (grey, earlier location), and 104 is new (blue). Matched points appear at their later positions.

**ضبط الترافيرس المغلق** — أدخل إحداثيات البداية وسمت أول ضلع مقاسًا من الشمال الشبكي مع عقارب الساعة. اختَر اتجاه دوران المسار. اكتب كل محطة مرة واحدة، ومعها زاويتها الداخلية بالدرجات العشرية والمسافة الأفقية بالمتر إلى المحطة التالية. آخر ضلع يرجع تلقائيًا إلى البداية.

For a clockwise loop, start at E 500000, N 3000000 with first azimuth 0°. Paste these rows:

```csv
A,90,100
B,90,101
C,90,100
D,90,100
```

The perimeter is 401 m. Angular misclosure is 0° and the unbalanced endpoint is 1 m east of A. The tool distributes angular misclosure equally, then uses Bowditch corrections proportional to horizontal leg lengths. Review the reported errors against the job tolerances before using adjusted coordinates. The output line table includes observed-length legs, adjusted angles and azimuths, Bowditch E/N corrections, and each endpoint's coordinates before either adjustment and after both. Both tools create temporary layers. Use **Export → Save Features As…** to keep them.

## تجربة الأدوات الميدانية الست داخل QGIS

اسحب [ملف التدريب](examples/qgis_field_practice.gpkg) إلى نافذة QGIS واختَر الطبقات الثلاث. افتح **Survey Tools | أدوات المساحة** وحدّد الأداة والطبقة من القائمتين. كل نتيجة طبقة مؤقتة، وتقدر تراجع القيم من جدول صفاتها. لو حدّدت معالم قبل التنفيذ، الحساب يقتصر عليها. الحسابات أفقية على الشبكة المسقطة بالمتر، والسمت يبدأ من الشمال مع عقارب الساعة.

| الأداة | الطبقة والتجربة | النتيجة المتوقعة |
| --- | --- | --- |
| توزيع محطات على خط | alignment، فاصل 20 م | خمس نقاط عند 0، 20، 40، 60، 70 م. يبدأ الترقيم من جديد لكل جزء. |
| أطوال الأضلاع وسموتها | alignment | الضلع الأول 30 م وسمته 90°، والثاني 40 م وسمته 0°. |
| جدول إحداثيات أركان القطع | parcel | أربع نقاط مرقّمة وإحداثياتها، من غير تكرار ركن البداية. الحلقات الداخلية لها أرقام مستقلة. |
| توقيع نقطة بالسمت والمسافة | station، سمت 90° ومسافة 25 م | شرقيات 500025 وشماليات 3000000. |
| حساب المحطة وبُعد النقطة عن المحور | alignment، شرقيات 500032 وشماليات 3000010 | أقرب نقطة تقع عند المحطة 40 م وتبعد عن النقطة المدخلة 2 م. البعد غير موقّع. |
| ميول أضلاع الخطوط ثلاثية الأبعاد | alignment | ميل +2% للضلع الأول و−1% للثاني حسب اتجاه رسم الخط. يشترط وجود Z بالمتر لكل رأس. |

للتجربة على لابتوب محدود الموارد، ابدأ بالملف المرفق. تقليل فاصل المحطات بيزوّد عدد النقاط الناتجة. الأدوات تستخدم خطوطًا بأضلاع مستقيمة، وتحسب لكل جزء مستقل في المعالم متعددة الأجزاء.

## Neighborhood service workflow | تحليل خدمات الأحياء

Enable Processing and Survey Tools. Open **Processing Toolbox → Survey Tools → Neighborhood service indicators**. In [the sample GeoPackage](examples/neighborhood_services.gpkg), use `neighborhoods`, `schools` and the numeric `population` field. Choose a **new** .gpkg filename on a drive supporting hard links. Open the resulting `indicators` layer in QGIS.

فعّل Processing وإضافة أدوات المساحة. افتح صندوق أدوات المعالجة واختار **أدوات المساحة ← مؤشرات خدمات الأحياء**. استخدم طبقة الأحياء `neighborhoods` ونقط المدارس `schools` وحقل السكان `population` من المثال. احفظ باسم جديد بامتداد .gpkg وافتح طبقة `indicators`. عدد الخدمات المتوقع للأحياء A وB وC وD بالترتيب هو 2 و0 و1 و1. المعدل لكل عشرة آلاف نسمة بيكون فارغ لو السكان صفر أو القيمة مفقودة.

The algorithm ID is `surveytools:neighborhood_services`. It runs the existing count and indicator operations in order. The output retains their counts and NULL handling. Filter on `"needs_review" = 1` to check areas touching a service on their boundary or sharing a point with another area. The flag does not reassign services. A zero means no such case was found.

راجع الأحياء اللي فيها `needs_review = 1`. العلامة بتنبهك لنقطة على الحد أو في أكتر من حي، ومش بتغيّر العد تلقائيًا. اختار مجلد محلي بيدعم الروابط الصلبة زي NTFS. الأداة مش بتستبدل ملف موجود.

## Automation and batch execution | تشغيل الدفعات

See the [English and Arabic walkthrough](docs/batch.md). Use **Plugins → Survey Tools → Automation** for a background task, or **surveytools:workflow** in Processing. Start with [points.json](examples/points.json). Keep a separate output folder per run.

اختار الأتمتة من قائمة أدوات المساحة وشغّل [مثال الدفعات](examples/batch_xy.json) على مجلد [البيانات التجريبية](examples/batch). راجع تقرير التنفيذ قبل استخدام النتائج.
