# Remaining limits

- Live Overpass did not return usable XML. Use bounded Geofabrik extracts. WorldClim requires locally licensed files. HydroBASINS is unverified beyond endpoint and builder checks.
- Provider country labels differ. Arabic aliases depend on Natural Earth or source fields. geoBoundaries has no universal parent keys. Derive spatial candidates explicitly and verify before legal use. Consult [boundary semantics](../../phase4/administrative-boundaries.md).
- Split ambiguous date-line features explicitly. No automatic vertical grids, general geodesic overlays or raster warp. No determination of pixel correctness or national dataset completeness.
- Legacy encoding without a BOM may require manual choice. Incomplete, mixed-family or dimensionality-changing repairs require preprocessing. GDAL OSM supports a subset of relation semantics. Non-area collections may need a dedicated reader. Inspect native warnings.
- Indexed overlays, OSM selections and exact duplicate digests consume memory. Limit regions on modest machines. Decoder calls, network reads, and file locks may delay cancellation. Cache access is serialized and active downloads do not resume across process death.
- System HTTPS settings may differ from enterprise QGIS proxy settings. Offline installation and a local project remain available. The new Processing options use JSON until the later selector. Project-owned GUI objects are not touched.
- Public distribution, Windows GIS behavior, printed credits and final acceptance remain open. No AI service required.
