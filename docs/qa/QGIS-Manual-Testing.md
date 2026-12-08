# QGIS Survey Tools — أدوات المساحة

## Manual QA / الاختبارات اليدوية

Environment: QGIS Desktop 3.44.16 on Windows, as recorded in the prior testing conversation. All nine tools were reported successful for the exercised scenarios; PDF export is a preliminary smoke-test pass. This is a retrospective record, not a fresh test run.

| # | العربية | English | Function | Manual QA |
|---|---|---|---|---|
| 1 | استيراد نقاط CSV | Import CSV points | Import coordinate points | PASS — prior test record |
| 2 | تصدير إحداثيات النقاط إلى CSV | Export XY points to CSV | Export point coordinates | PASS — prior test record |
| 3 | تحويل إحداثيات الطبقة | Transform layer coordinates | Transform between CRSs | PASS — UTM transformation executed |
| 4 | حساب الأطوال أو المساحات | Measure length or area | Measure geometry | PASS — length 10.008005 m; area 100.40 m² |
| 5 | حصر المعالم حسب الطبقة | Count features by layer | Count layer features | PASS — tester confirmation; exact count not recovered |
| 6 | تصدير الخريطة الحالية إلى PDF | Export current map to PDF | Export map view | Preliminary PASS — one-page PDF opened and displayed a point |
| 7 | فحص البيانات المساحية | Check survey data | Check survey data | PASS — no errors reported in executed checks |
| 8 | التقاطع العكسي بثلاث نقاط | Three-point resection | Determine station coordinates from control points and readings | PASS — built-in example |
| 9 | مقارنة نموذجي ارتفاعات | Compare two DEMs | Compare elevations at a selected point | PASS — synthetic example |

## Results / النتائج

- Length: 10.008005 m. Area: 100.40 m² (reported difference 0.4% from the 100 m² reference).
- PDF: one page opened with a visible point, according to the prior test record and tester confirmation. Complex map layout fidelity remains untested.
- Three-point resection: E = 100.0000, N = 100.0000; displayed maximum angular difference 0.0000°. This does not independently establish field accuracy.
- DEM comparison: initial test rasters had invalid-looking extents/statistics including NaN and returned no elevation. Replacement synthetic rasters DEM_Test_1 and DEM_Test_2 returned A = 100.000 m, B = 110.000 m, B − A = +10.000 m. The tool reported adding a labeled difference point to the map.

## Limitations / حدود الاختبار

English labels and ordering follow the photographed menu. The Arabic labels in the table were aligned with the menu strings in `survey_tools/plugin.py` on 2026-12-07 (rows 4 and 5 previously used paraphrases); they were not re-captured from a Windows screen. Results are based on prior conversation records, tester confirmation and available screenshots; original photos are not embedded. Exact plugin build and all raw output files were not independently verified. Real-world DEM coverage, vertical datum compatibility, field accuracy and additional edge cases remain unverified. No plugin source code was changed.
