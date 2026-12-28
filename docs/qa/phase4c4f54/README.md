# F5.4 · Native GHSL export and common coverage

In Earth Engine GPW / GHSL processing, select **GHSL 2020 direct GeoTIFF**
(mode 4), a registered project, 2020, audited 4B polygons and a new folder.
Use the existing sign-in action first. The mode always downloads the bounding
rectangle. It requests 512×512 or smaller native windows through computePixels,
checks pixel coordinates and writes one 100 m World Mollweide GeoTIFF with
NoData −9999, plus status.json with SHA-256 and valid cell count. Maximum
100 million cells. The rectangle includes land outside the polygons.
Do not use the WGS84-only COUNT_GRID reader for this projected file.

## Evidence

Run [check.js](check.js) in Earth Engine. The direct native GeoTIFF request
returned HTTP 400 for World Mollweide. Three WGS84 previews and three
native arrays were downloaded via the authenticated Code Editor.
[Fixtures](../../../qa/phase4c4/f54) cover 0.015 degree windows in Alexandria,
Luxembourg and Singapore. Preview TIFF values are resampled and excluded
from scoring. The samples come from JRC GHS-POP R2023A, European Commission
Joint Research Centre, [catalog and attribution](https://developers.google.com/earth-engine/datasets/catalog/JRC_GHSL_P2023A_GHS_POP).

QGIS tests supply the downloaded arrays in place of the authenticated
computePixels transport and supply the sample extents. They open the actual
preview TIFFs, compare every exported native count, and reject a one-pixel
shift. The QGIS Python environment has no Google session. These tests do
not verify a live SDK connection or the Google Drive path for GHSL.

## Coverage and discrepancy

[boroughs.csv](boroughs.csv) covers all 16 Mexico City boroughs. Use FAO GAUL
2015 ADM2 in Distrito Federal, 2020 WorldPop Mexico, GHSL and UN-adjusted GPW
on their own grids. Match names to INEGI state 09 plus MUN, using LOC 0000
and POBTOT from [INEGI ITER](https://www.inegi.org.mx/contenidos/programas/ccpv/2020/datosabiertos/iter/iter_09_cpv2020_csv.zip).
Coverage is valid weight divided by total weight. No tolerance or imputation.
GPW and GHSL were complete in 16. Eight also had complete WorldPop coverage.
Use common_sample, not individual per-model scores.

| Model | n | MAPE | WAPE |
|---|---:|---:|---:|
| WorldPop | 8 | 46.05% | 37.04% |
| GHSL | 8 | 40.63% | 33.84% |
| Adjusted GPW | 8 | 42.62% | 34.39% |

Large discrepancies, especially Tlalpan and Milpa Alta, warrant checking
2015 geometry against 2020 census boundaries. This is a coverage-selected
sample, not an independent accuracy ranking. The original F5.3 masks remain
unchanged. Do not assume water or empty cells without separate evidence.
