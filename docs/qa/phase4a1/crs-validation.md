# Horizontal validation

test_global_grid verifies the WGS84 equatorial degree against 6378137 × π/180 = 111319.490793 m within 0.001 m and a geodesic 0–1° square against 12308778361 m² within 1 m². Tests exercise the actual QgsDistanceArea implementation. [Regional outputs](international-validation.md) list working EPSG codes. Use the [selection rules](../../phase4/crs-strategy.md). A projected overlay is planar. EPSG:6933 is equal area, not a universal metric distance CRS.

Axis contract is GIS XY. The save path checks available QGIS operation details and rejects unavailable preferred operations. A null accuracy is unknown. The runtime PROJ version governs GDAL transformation options. Use two raster requests at the antimeridian. Avoid planar overlays on unsplit crossing shapes. Obtain licensed grids from approved QGIS/PROJ channels. No grid download, vertical conversion or guarantee for arbitrary datum pairs.
