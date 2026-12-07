# QGIS Survey Tools — أدوات المساحة

## Tool catalog / قائمة الأدوات

Order follows the English plugin menu photographed by the tester. Arabic labels are translations where the exact UI label was not captured.

| # | العربية | English | Function | Manual QA |
|---|---|---|---|---|
| 1 | استيراد نقاط CSV | Import CSV points | Import coordinate points | Not independently verified |
| 2 | تصدير إحداثيات النقاط إلى CSV | Export XY points to CSV | Export point coordinates | Not independently verified |
| 3 | تحويل إحداثيات الطبقة | Transform layer coordinates | Transform coordinates between CRSs | Not independently verified |
| 4 | قياس الطول أو المساحة | Measure length or area | Measure geometry | Not independently verified |
| 5 | عد المعالم حسب الطبقة | Count features by layer | Count layer features | Not independently verified |
| 6 | تصدير الخريطة الحالية إلى PDF | Export current map to PDF | Export map view | Inconclusive: photographed PDF appears blank |
| 7 | فحص البيانات المساحية | Check survey data | Check survey data | Tester reported no errors in executed checks |
| 8 | التقاطع العكسي بثلاث نقاط | Three-point resection | Determine station coordinates from three control points and readings | Executed built-in example; E=100, N=100; displayed angular residual 0.0000° |
| 9 | مقارنة نموذجي ارتفاعات | Compare two DEMs | Compare elevations at a selected point | PASS — synthetic example |

## Manual test evidence / نتائج الاختبار اليدوي

Environment: QGIS Desktop on Windows, photographed by the tester. Exact QGIS and plugin versions were not established from these photographs.

### Three-point resection
The example returned E = 100.0000, N = 100.0000 and a displayed maximum angular difference of 0.0000°. This demonstrates execution of the example, not independent field accuracy.

### Compare two DEMs
- Initial test rasters had invalid-looking extents/statistics (including NaN); the tool reported no elevation at the selected point.
- Replacement synthetic rasters DEM_Test_1 and DEM_Test_2 produced A = 100.000 m, B = 110.000 m, B − A = +10.000 m, matching the expected difference.
- The tool reported adding a labeled elevation-difference point to the map.
- Real-world raster coverage, vertical datum compatibility and additional edge cases remain unverified.

### Limitations / حدود الاختبار
This report records observed screenshots and tester statements, not a new automated test run. Original photographs have not been embedded; they remain with the tester. A blank-looking PDF is not counted as a pass. Unverified tools are not classified as failed. No plugin source code was changed.
