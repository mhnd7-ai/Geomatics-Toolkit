# Geomatics Toolkit QA audit

Tested 2026-12-05 against main at `36ccbf702f3e268c3fe8874ef916986c7a56eb31` plus the two fixes in this PR. The release package exercised was Survey Tools 1.1.0. The strongest host evidence is for QGIS Desktop on Debian. The Windows CAD, Esri and photogrammetry acceptance tests remain open.

## Outcomes and evidence

| Status | Meaning in this report |
|---|---|
| PASSED | The named check executed and met its stated expectation. |
| FAILED | An executed check produced a wrong result. Baseline failures and their retests appear below. |
| SIMULATED | A substitute supplied a host interface, file picker, cursor or input. Only the named component was exercised. |
| BLOCKED | Execution required an unavailable application, license, device or dataset. |
| NOT TESTED | No execution evidence for the stated case. |

| Baseline finding | Impact | Retest |
|---|---|---|
| FAILED — coordinate CLI accepted NaN, printed two NaNs and exited 0 | A batch consumer could accept an unusable transformed point | PASSED — reject nonfinite input/output, retain XY order, and return a CLI error for invalid transformations. |
| FAILED — native polygon count accepted two undefined CRSs | Equal invalid CRS objects bypassed the common-reference check | PASSED — reject missing and mismatched CRSs before invoking Processing. Known matching layers still return the expected count. |

[Baseline reproductions](baseline.txt) · [22 unit and CLI tests](unit.txt) · [9 PyQGIS integration tests](qgis.txt) · [QGIS Desktop transcript](desktop.txt) · [Tk GUI transcript](tk.txt) · [Load results](large.txt) · [Runtime and archive inventory](environment.txt)

## Python and exchange tools

| Tool | Status and check | Remaining acceptance work |
|---|---|---|
| surveying.distance, azimuth, forward | PASSED — 3–4–5 distance, east bearing, coincident-point rejection and eastward offset | Independent field traverse and closure. Calculations assume planar coordinates. |
| surveying.polygon_area | PASSED — 100-unit square and centimetre-scale parcel at projected coordinates, both orientations and repeated closing vertex | Self-crossing polygon interpretation NOT TESTED. |
| coordinate_transform.py | PASSED — EPSG:4326 to UTM 36N central meridian (500000 m, 0 m), inverse from UTM 36S false northing, invalid latitude, CRS, NaN and infinity | Grid-dependent datums, epochs, vertical transformation and survey control calibration NOT TESTED. |
| compare_surveys.py | PASSED — matched, new, missing, horizontal and signed vertical changes, inclusive tolerance, output collision | Confirm units and datum from acquisition records before comparing field jobs. |
| survey_points.read_points | PASSED — CSV shape and numeric limits, duplicate IDs, empty input, overflow/underflow, malformed quotation, valid example | Large input performance sampled below. |
| survey_points.py AutoCAD / Civil 3D | PASSED — XYZ and PNEZD row values, axis order, signed heights, CLI paths containing spaces | Native point import BLOCKED. |
| field_exchange.export_control | PASSED — headerless PIX4Dmapper and labelled Metashape output, order and negative height, preserved existing file | Native import in both products BLOCKED. |
| field_exchange.reduce_shots | PASSED — oriented observations with horizontal and inclined sights, instrument and prism heights | Real instrument observations and corrections for curvature/refraction NOT TESTED. |
| field_exchange.audit_gga / audit_gga_statuses | PASSED — fixed/float/no-fix, MSL height, checksum and decoding errors, source line and continuation, empty-input cleanup | Independent receiver replay and field accuracy BLOCKED by lack of surveyed observations. |
| field_tools_gui.pyw | PASSED — real Tk widgets selected and exported all four tools, read preview, on-disk rows and counts. SIMULATED — save dialog returned a temporary path. | Interactive native file chooser, cancellation, Windows scaling and screen reader NOT TESTED. |
| layout_pdfs.export_batch | PASSED — QGIS wrote a nonempty PDF under a new numbered filename | Full multipage visual inspection and disk-full recovery NOT TESTED. |

[GNSS result in the actual Tk window](field-window.png)

## QGIS scripts and packaged plugin

The desktop probe ran the qgis executable with a temporary profile and X display. It loaded the extracted release using the QGIS plugin manager API, invoked the registered menu action and closed the resulting dialog. The separate nine-test suite ran real QGIS/Qt/GDAL algorithms with an interface fixture and scripted file choosers. Its host interface was SIMULATED. It did not operate the desktop menus for all nine actions.

| Tool | Status and observation |
|---|---|
| survey_tools classFactory, initGui, open, unload | PASSED inside QGIS Desktop. Plugin loaded from the profile, opened a modal dialog, and unloaded. |
| qgis/import_survey_points.py | PASSED inside QGIS Desktop. Three PointZ features, first XYZ matched fixture, geographic and US-foot CRSs rejected. |
| qgis/count_points.py | PASSED inside QGIS Desktop. One of three survey points inside test polygon, both CRS guards exercised. |
| qgis/export_layouts.py | PASSED inside QGIS Desktop. One ordinary layout produced a 2,998-byte PDF. Enabled atlas exclusion NOT TESTED. |
| Plugin CSV import / XY export | PASSED in PyQGIS. Three records round-tripped, nonfinite coordinate rejected. |
| Plugin reprojection | PASSED in PyQGIS. Target EPSG:3857 assigned and control easting checked to 0.01 m. |
| Plugin measurement | PASSED in PyQGIS. WGS84 reference distances and areas compared to 0.1 m and 0.1 m² respectively. |
| Plugin inventory / data check | PASSED in PyQGIS. Three features counted, duplicate XY reported in English and Arabic. |
| Plugin map PDF | PASSED in PyQGIS. Real layout exporter wrote a PDF signature. Cartographic appearance NOT TESTED. |
| Plugin three-point resection | PASSED. Worked dialog example, known station and orientation under reordered sights, invalid inputs and danger circle. |
| Plugin DEM comparison | PASSED in PyQGIS. Two generated rasters in different horizontal CRSs yielded 35 m, 42 m, delta +7 m. Covered NoData, out-of-bounds, selection and labelled point. Vertical datum equivalence requires field metadata. |
| dist/survey_tools-1.0.0.zip and 1.1.0.zip | PASSED ZIP member CRCs. Current archive contents matched checkout and loaded on 3.40.6. Historical 1.0.0 desktop behavior NOT TESTED. |

[Packaged plugin dialog captured inside QGIS Desktop](survey-dialog.png)

## Commercial hosts and manual acceptance

No licensed host was accessible for these runs. A file-format pass or a helper receiving Python tuples establishes only the behavior described. For each manual run, record product build, CRS, linear and vertical units, fixture, observed values, command log and screenshot.

| Tool and status | Manual procedure and expected result |
|---|---|
| AutoCAD GEOMDIST — PASSED (operator-reported) | APPLOAD geom-distance.lsp. Pick (0,0,0) and (3,4,0) in WCS. Expect 5 drawing units. Repeat with cancellation. |
| AutoCAD GEOMIMPORTXYZ — PASSED (operator-reported; individual cases not verified) | Import the exported XYZ example into a clean metre drawing. Inspect all three POINT entities, including Z = −0.25. A malformed middle row should create none. |
| AutoCAD GEOMLAYERLENGTHS — PASSED (manual cases observed) | Select two same-layer lines of lengths 5 and 2. Expect count 2 and length 7. Repeat with arcs, 3D polyline and excluded mesh. |
| AutoCAD GEOMSHEETS — PASSED (six manual cases observed) | Copy a disposable paper layout to S-001 and S-002, verify viewports. Retry with an existing target and from model space. Check no extra layouts. |
| Civil 3D PNEZD import / GEOMCOGOGRADE — BLOCKED | Import the example using comma-delimited PNEZD. Inspect number, N/E/Z and description. Use two COGO points with 30/40 horizontal offsets and +1 m rise. Expect 50 m and +2%, reversed −2%, same XY undefined. |
| ArcGIS Pro Geomatics.pyt / ImportSurveyCSV / import_survey_points.py — BLOCKED | Add toolbox, import to a fresh file geodatabase with a metre projected CRS. Verify three PointZ features and attributes. Repeat with existing name and feet CRS. |
| ArcGIS Pro AuditPointElevations / elevation_audit.py — BLOCKED host, PASSED Python helper | SIMULATED cursor input covered inclusive boundary, signed differences, missing values and interrupted iteration cleanup. Run on a PointZ class with null attributes and check report and geoprocessing counts. |
| ArcGIS Pro export_layouts.py — BLOCKED | Open an APRX with ordinary layouts and an enabled map series. Export, check numbered readable PDFs and exclusion of the series. |
| PIX4Dmapper / Metashape — BLOCKED | Import each generated control file into its named product, assign known project CRS, inspect point 101 XYZ and all three labels. Confirm signed elevation and field mapping. |

## Dependencies, automation and limits

- The only declared pip dependency is pyproj >=3.6,<4. The local transform tests used pyproj 3.7.1 and PROJ 9.6.0. Tk 8.6, QGIS 3.40.6, Qt 5.15.15, PyQt 5.15.11 and GDAL 3.10.3 came from the system. Processing and GDAL actually ran. ArcPy, Autodesk Visual LISP/ActiveX and Civil 3D COGO objects require their respective hosts. Exhaustive dependency-version combinations and a vulnerability database scan were NOT TESTED.
- The existing GitHub Actions workflow triggers on every push and pull request. It covers Python 3.10/3.12 on Linux, Windows unit and Tk tests, and PyQGIS on Debian. This PR adds large-data checks and the packaged QGIS Desktop probe with a screenshot and transcript artifact. Use the PR checks for results on the submitted revision.
- The large-data test generated 100,000 unique survey points and 150,000 GGA observations. It checked every exported XYZ/control row and the GNSS status frequencies. The recorded seconds describe a single local run. Peak memory, simultaneous writers, licensing throughput, million-feature desktop rendering and long-duration runs are NOT TESTED.
- Examples supplied fixtures. Existing media, installation notes, license and usage guides were supporting materials. Previously committed screenshots and videos were excluded from this run's evidence.
- Remaining manual QGIS work includes installing through the ZIP picker on another supported version, comparing a rendered map with a reference sheet, keyboard/RTL layout, a production-size project, and field controls with documented uncertainty. Physical receivers, total stations, independently surveyed coordinates and licensed target applications were unavailable.

Reproduce the portable checks with `python -m unittest discover -v` and `python tests/large_exchange.py`. Run `python tests/field_exchange_window.py` with Tk and a display. The workflow contains the commands for both the PyQGIS fixture and the separate QGIS Desktop process.

## Manual AutoCAD follow-up — 2026-12-13

The operator ran AutoCAD on a physical Windows laptop. The original audit above describes the earlier environment. GEOMDIST and GEOMIMPORTXYZ completion was confirmed by the operator; their detailed transcripts are not reproduced here. GEOMLAYERLENGTHS screenshots show single-object lengths 62.8319, 15.708, 30 and 17 drawing units, and grouping by layer: TEST_ROADS (1 object, 100 units), layer 0 (8 objects, 175.5398 units). LIST independently shows the TEST_ROADS line length of 100 and a polyline length of 17. GEOMSHEETS screenshots show S-001 through S-003 created, existing-name rejection, zero and negative copy-count rejection, model-space rejection, and rejection of a 300-copy request exceeding the paper layout limit. Screenshots remain in the operator's chat; image files have not been committed. Exact AutoCAD build, drawing units, viewport equivalence, and unobserved edge cases remain unverified. Civil 3D and other commercial host tests remain open.
