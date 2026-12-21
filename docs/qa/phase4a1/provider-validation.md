# Product and access audit

See [official links and terms](../../phase4/data-licensing.md), [HTTP observations and hashes](providers.txt), [raster and basin results](grids.txt). No credential, paid subscription or national dataset packaged.

- geoBoundaries catalog and Natural Earth ZIPs fetched. Cached real Egyptian HDX, gbOpen and Geofabrik files reused to hold snapshots constant. Overpass returned 502 for a bounded request. No endpoint cycling. geoBoundaries documentation returned 403 but the catalog responded.
- WorldPop historical unconstrained counts listing available. Select ISO3 and year 2000–2020. Actual Fiji 2020. Year list describes the series, not guaranteed country availability. Density is a distinct local product, never summed as counts.
- Copernicus GLO-30 and ESA v200 2021 each used two adjacent Egypt tiles. See [cell results](raster-validation.md).
- An initial HydroBASINS regional request exceeded the configured transfer cap. Greenland standard v1c ZIP succeeded. Level 03 retained all four polygons including three invalid, with HYBAS_ID, NEXT_DOWN, MAIN_BAS and PFAF_ID. Select the appropriate member, check terms before accepted_license, validate before overlay. HydroSHEDS core has a separate product page. Local georeferenced grids supported, no verified hosted core extraction.
- WorldClim 2.1 product page reachable, terms page 403. No automatic retrieval. The WorldPop catalog page also returned 403. A 200 response from a distribution server is not a redistribution grant.
