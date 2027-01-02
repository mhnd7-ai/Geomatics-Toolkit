<img src="docs/media/logo.png" width="110" alt="Geomatics Toolkit survey prism logo">

# Geomatics Toolkit

**QGIS 3.44.16 is recommended.** QGIS 3.40.6 remains supported and monitored. See [multi-domain indicators](docs/phase4/indicators.md) and [health services](docs/phase4/health.md).

[Hospital D · Offline dashboard, scheduled refresh and audit · لوحة المستشفيات والتحديث والتدقيق](docs/phase4/hospitalD/README.md)

[Hospital C · استخراج ومراجعة بيانات المستشفيات](docs/phase4/hospitalC/README.md)

[Hospital B · مراجعة المستشفيات لكل دولة](docs/phase4/hospitalB/README.md)

[Hospital coverage and evidence · تغطية المستشفيات ومصادر البيانات](docs/phase4/hospitalA/README.md)

Import field points, check repeat surveys and prepare GIS or CAD deliverables. The **Survey Tools** plugin puts nineteen workflows inside QGIS, with an Arabic or English interface. The toolkit also includes Python, ArcPy and AutoLISP tools for survey records and drawing layouts.

[![Tests](https://github.com/mhnd7-ai/Geomatics-Toolkit/actions/workflows/tests.yml/badge.svg)](https://github.com/mhnd7-ai/Geomatics-Toolkit/actions/workflows/tests.yml) · [MIT license](LICENSE) · [English and Arabic usage guide](USAGE.md)

## New on 14 December 2026 · AutoCAD Survey 1.0.0

[Six survey commands for Windows · إعلان الأدوات الستة](autocad/RELEASE.md) — [Download ZIP](autocad/Geomatics-Survey-1.0.0.zip?raw=true) · [دليل الاستخدام](autocad/SURVEY-AR.md)

## Archived Survey Tools 1.1.1 video · فيديو تعليمي لإصدار سابق

The recording uses Survey Tools 1.1.1. For the current 1.10.1 Experimental build see [installation below](#qgis-1101-experimental-candidate). Choose a 30-second walkthrough: [English](docs/media/survey-tools-1.1.1-en.mp4) · [العربية](docs/media/survey-tools-1.1.1-ar.mp4)

## PIX4Dmapper, Metashape, Total Station and GNSS

Extract the [toolkit ZIP](https://github.com/mhnd7-ai/Geomatics-Toolkit/archive/refs/heads/main.zip) and open `field_tools_gui.pyw` with Python 3.10+ and Tk. Choose a workflow, select **Use example** or browse for your input, then click **Export CSV**.

| Workflow | Output |
| --- | --- |
| PIX4Dmapper | Headerless, comma-separated projected control points for the GCP/MTP Manager. |
| Metashape Professional | Labelled marker coordinates for Reference Import. Verified with three markers in the Metashape Pro 2.3.2 desktop demo. |
| Total station | Local E, N and Z from oriented azimuth, zenith angle, slope distance, instrument height and prism height. |
| GNSS | GGA observation report with RTK status, satellite count, HDOP, coordinates, MSL height and checksum failures. |

[Arabic field guide, sample files and Metashape screenshot](docs/field-exchange.md)

## AutoCAD, Civil 3D and ArcGIS Pro

Download and extract the [toolkit ZIP](https://github.com/mhnd7-ai/Geomatics-Toolkit/archive/refs/heads/main.zip). These tools run inside their respective applications.

| Application | Tool | Result |
| --- | --- | --- |
| AutoCAD for Windows | Load [geom-survey.lsp](autocad/geom-survey.lsp) with `APPLOAD`. | Six survey commands for coordinates, CSV export, tables, numbering, areas and azimuths. |
| AutoCAD for Windows | Load [geom-layer-lengths.lsp](autocad/geom-layer-lengths.lsp) with `APPLOAD` and run `GEOMLAYERLENGTHS`. | Counts selected curves and totals their lengths by drawing layer. |
| Civil 3D for Windows | Load [geom-cogo-grade.lsp](civil3d/geom-cogo-grade.lsp) with `APPLOAD` and run `GEOMCOGOGRADE`. | Pick two COGO points to read horizontal distance, signed elevation change and grade. |
| ArcGIS Pro | In Catalog, add [Geomatics.pyt](arcgis_pro/Geomatics.pyt) as a toolbox. | Import survey CSV files as PointZ features or compare geometry Z with a recorded elevation field and export the differences. |

[Arabic instructions and worked checks for all three applications](docs/desktop-survey-tools.md)

### Try the six AutoCAD survey commands

Use AutoCAD for Windows with AutoLISP and ActiveX. In a blank drawing, open the Model tab, load [geom-survey.lsp](autocad/geom-survey.lsp) with `APPLOAD` and run `GEOMDEMO`. Select both rectangles with `GEOMAREA` to check the totals of 7,200 square drawing units and 460 drawing units of perimeter.

| Command | What it does |
| --- | --- |
| `GEOMAREA` | Reports individual and summed areas and perimeters of simple closed lightweight polylines. Overlapping areas count separately. |
| `GEOMCOORD` | Labels points and lightweight polyline vertices with WCS X, Y and Z. |
| `GEOMEXPORT` | Writes the selected coordinates to CSV with a sequential ID. |
| `GEOMTABLE` | Places a coordinate table in model space. |
| `GEOMNUMBER` | Numbers points and closed lightweight polylines with an optional prefix and starting number. |
| `GEOMBEARING` | Labels straight segments with horizontal length and clockwise azimuth from WCS +Y. Skips arcs. |

[دليل التجربة بالعربي](autocad/SURVEY-AR.md) · [Manual test photos and observations (PDF, 11 pages)](autocad/Geomatics_Toolkit_AutoCAD_Test_Evidence.pdf)

## QGIS 1.10.1 experimental candidate

**Experimental review.** [Historical Linux shutdown incidents](docs/qa/phase4b1/crash-investigation.md) predate subsequent lifecycle changes. Consult the [F7.7 paired Desktop checks](docs/qa/phase4c4f77/README.md) and the latest PR results before merging. The original cause remains unconfirmed.

النسخة تجريبية. حصلت أعطال إغلاق في بناء سابق. راجع اختبارات الإغلاق الحالية قبل الدمج، لأن سبب العطل القديم لسه غير مؤكد.

[Global Atlas Generator](docs/phase4/phase4b-user-guide-en.md) · [مولد الأطلس العالمي](docs/phase4/phase4b-user-guide-ar.md) · [Screenshots](docs/qa/phase4b1/screenshot-gallery.md)

[Global atlas data | بيانات الأطلس العالمي](docs/phase4/architecture.md) · [Provider terms](docs/phase4/data-licensing.md) · [Verification](docs/qa/phase4b1/README.md)

Processing → Toolbox → Survey Tools → Global atlas data. Each operation needs a **new** output folder. Inspect metadata.json before using data.gpkg. Network requests are explicit. Review a workflow before running it.

افتح صندوق المعالجة وابحث عن «بيانات الأطلس العالمي». اختار مجلد جديد لكل نتيجة. راجع المصدر والرخصة في ملف البيانات الوصفية. اختبار اللاب مؤجل لآخر المرحلة الرابعة.

### Previous workflows and archived 1.8.1 kit

[Run Full Workflow | تشغيل سير العمل الكامل](docs/phase3d.md) opens from Plugins → Survey Tools → Automation. Try a survey, service study, parcel or repeat survey in an empty folder.

[Windows QA kit](dist/Geomatics-QGIS-v1.8.1-Final-Testing-Kit.zip) · [Kit SHA-256](docs/qa/v1.8.1/downloads.sha256) · [دليل الاختبار على ويندوز PDF](docs/qa/v1.8.1/FINAL_MANUAL_TESTING_AR.pdf) · [Checklist](docs/qa/v1.8.1/FINAL_ACCEPTANCE_CHECKLIST.xlsx)

Extract the outer kit and install only the ZIP in 01-Installable-Plugin. Use a disposable profile. Windows acceptance and maintainer approval are pending.

[Visual builder, atlas and reports | الباني والأطلس والتقارير](docs/phase3b.md) · [اختبارات اللابتوب](docs/qa/v1.8.1/final-acceptance-ar.md) · [Checksums](docs/qa/v1.8.1/downloads.sha256)

[Run workflows and batches | تشغيل الدفعات](docs/batch.md) in QGIS with the current review ZIP. The 19 original dialog actions remain. Use the separate **Automation** menu action or **surveytools:workflow** in Processing. [QA evidence](docs/qa/v1.8.1/README.md) · [Released 1.5.0](https://github.com/mhnd7-ai/Geomatics-Toolkit/releases/tag/v1.5.0)

## Install in QGIS

1. In QGIS 3.40 or a later 3.x release, enable the built-in **Processing** plugin.
2. Download [survey_tools-1.10.1.zip](dist/survey_tools-1.10.1.zip) using **Download raw file**. Keep the ZIP compressed.
3. Open **Plugins → Manage and Install Plugins → Install from ZIP**. Choose the downloaded file and click **Install Plugin**.
4. Open **Plugins → Survey Tools | أدوات المساحة** and choose your interface language.

## Try neighborhood service analysis

Load both layers from the [synthetic four-neighborhood example](examples/neighborhood_services.gpkg).
Choose **Service distribution by neighborhood**, select `neighborhoods` and `schools`, and run.
Use one point per facility and non-overlapping neighborhood polygons. Review facilities
on shared boundaries separately. The output retains neighborhoods with no facilities.
Choose **Population and service indicators** on the resulting layer, select `population`
and `service_count`, and run. The temporary output includes ellipsoidal area in km²
(`area_km2`), residents per km² (`pop_km2`) and facilities per 10,000 residents
(`svc_10k`). Missing population leaves both indicators NULL. Zero population leaves
the per-capita rate NULL. Use graduated symbology on `svc_10k` to compare districts.

## Try a point check

Download the [three-point example](examples/plugin_points.csv) using GitHub's **Download raw file** control. In the plugin, choose **Import CSV points**, click **Run**, open the CSV and choose **EPSG:4326 — WGS 84**. Select **Check survey data**, choose the imported layer and click **Run**. Points BM-01 and BM-03 share the same coordinates. The report shows their QGIS feature IDs.

| Find coincident points | Count survey features |
| --- | --- |
| [![Coincident-point report](docs/media/check.png)](docs/media/check.mp4) | [![Feature count for the sample](docs/media/inventory.png)](docs/media/inventory.mp4) |
| [Watch the check (9 seconds)](docs/media/check.mp4) | [Watch the count (9 seconds)](docs/media/inventory.mp4) |

## QGIS tools

| Tool | Input and result |
| --- | --- |
| Import CSV points | UTF-8 comma-separated file with exactly the headers `id,x,y`. Specify the source CRS. For geographic coordinates, x is longitude and y is latitude. |
| Export XY points to CSV | Writes horizontal coordinates in the layer CRS for each single-point feature. Uses the `id` attribute if available, otherwise the QGIS feature ID. Record the CRS alongside the CSV. |
| Transform layer coordinates | Creates a copy in the chosen target CRS. |
| Measure length or area | Reports each line length in metres or each polygon area in square metres, plus the layer total, using the WGS84 ellipsoid. |
| Count features by layer | Lists the feature count for every vector layer in the project. |
| Export current map to PDF | Writes the visible layers at the current map view to one PDF. |
| Check survey data | Reports missing CRS, empty or invalid geometries and exact XY duplicates among single points. |
| Three-point resection | Enter planar eastings, northings and three clockwise horizontal circle readings in decimal degrees. Shows the station, orientation and worked steps. |
| Compare two DEMs | Click a location to sample band 1 in two loaded elevation rasters. Adds a temporary point labelled with the signed elevation difference in metres. |
| Compare repeat surveys | Compare two point-number CSVs on a common metre grid and vertical datum. The temporary point layer shows horizontal and vertical changes, new and missing points. |
| Adjust closed traverse | Enter start coordinates, first grid azimuth and one interior angle and outgoing horizontal distance per station. Draws adjusted legs with raw and adjusted endpoints in the attribute table. |

The six field geometry tools create temporary vector layers on a projected metre grid. Use selected features or a whole layer. Try the [three-layer practice GeoPackage](examples/qgis_field_practice.gpkg) and the [Arabic walkthrough with expected values](USAGE.md#تجربة-الأدوات-الميدانية-الست-داخل-qgis).

| Tool | Output |
| --- | --- |
| Station points along lines | Regular chainages plus the endpoint of each line part. |
| Segment distances and azimuths | Horizontal length and grid azimuth for each straight segment. |
| Parcel corner schedule | Numbered points with coordinates and parcel, part and ring identifiers. |
| Stake out by azimuth and distance | Target coordinates from each origin point. |
| Locate a point along a line | Nearest position per line part with chainage and unsigned offset. |
| Segment grades from 3D lines | Horizontal run, signed rise and grade percentage per segment. |

[Worked examples for repeat surveys and traverse adjustment](USAGE.md#repeat-surveys-and-closed-traverses)

See the [worked resection and DEM walkthroughs](USAGE.md#three-point-resection).

Imported and reprojected layers are temporary. To keep one, right-click the layer and choose **Export → Save Features As…**.

## Python, GIS and CAD workflows

Install Python 3.10+ for the command-line tools. From the project directory, run:

```sh
python -m pip install -r requirements.txt
python survey_points.py civil3d examples/survey_points.csv survey_pnezd.csv
```

This creates a PNEZD file for Civil 3D. The field-survey scripts use the [survey CSV with elevations](examples/survey_points.csv). The plugin uses the [XY CSV](examples/plugin_points.csv).

| Workflow | Entry point |
| --- | --- |
| Import survey points with elevations | [QGIS](qgis/import_survey_points.py) · [ArcGIS Pro](arcgis_pro/import_survey_points.py) · [AutoCAD XYZ](autocad/geom-import-xyz.lsp) |
| Calculate planar measurements or transform coordinates | [Survey calculations](surveying.py) · [EPSG conversion](coordinate_transform.py) |
| Count points inside polygons | [QGIS script](qgis/count_points.py) |
| Prepare drawings and map sheets | [AutoCAD distance](autocad/geom-distance.lsp) · [Numbered layout copies](autocad/geom-sheets.lsp) · [QGIS layout PDFs](qgis/export_layouts.py) · [ArcGIS Pro layout PDFs](arcgis_pro/export_layouts.py) |

### Compare repeat surveys

Use the same point IDs, projected CRS, vertical datum and metre units for both visits. For example:

```sh
python compare_surveys.py baseline.csv revisit.csv changes.csv --horizontal 0.03 --vertical 0.02
```

The report lists signed coordinate differences and horizontal displacement. It flags matched points exceeding either tolerance and identifies new and missing IDs. Choose tolerances from the survey specification.

## Tests and compatibility

Run the Python tests with `python -m unittest discover -v`. On Debian with QGIS 3.40, Processing and PyQGIS installed, run the dialog integration tests with:

```sh
QT_QPA_PLATFORM=offscreen /usr/bin/python3 tests/qgis_workflows.py
```

The integration tests exercise CSV exchange, reprojection, measurements, counts, PDF creation, validation and both interface languages. ArcGIS Pro, AutoCAD and Civil 3D require their respective desktop environments for end-to-end verification.

See the [usage guide](USAGE.md) for application-specific examples and [contributing guide](CONTRIBUTING.md) to report a bug or propose a workflow.

[Health facility discovery and access atlas](docs/phase4/health-access.md)

[National indicators and validation for health atlases](docs/phase4/verification822.md)

[Global coverage and regional data (F8.2.5)](docs/phase4/coverage825.md)

[Global data coverage and gaps · التغطية العالمية والفجوات (F8.2.6-A)](docs/phase4/coverage826.md)

[Statistical refresh and historical series · التحديث والسلاسل الزمنية (F8.2.6-B)](docs/phase4/refresh826b.md)
