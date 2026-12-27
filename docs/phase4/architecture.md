# Global atlas data · 1.10.1 experimental

[Interface contract](interactive-selector.md) · [Settings](user-presets.md) · [Map](map-preview.md) · [Catalog coverage](global-coverage.md)

Use the [ZIP installation steps](../../README.md#install-in-qgis). Enable Processing and search for **Global atlas data** under Survey Tools. The input is a local file or provider options. Supply JSON in Options and a new folder within an existing directory. Default network operations require internet. Each result includes metadata.json. Open data.gpkg → result or data.tif with Add Layer. Keep metadata with the data.

| Processing ID after surveytools: | Example options | Output or action |
|---|---|---|
| geo_discover | {"iso":"EGY"} | Country, level, provider terms and release IDs. Use {"registry_only":true} for capabilities without a download. |
| geo_boundary | {"iso":"EGY","level":1,"query":"Alexandria"} | Matched regions. Inspect all matches before selecting an ID. |
| geo_import | {"x":"x","y":"y","source_epsg":4326,"required":["id"]} | CSV XY → audited GeoPackage. For a referenced vector use {}. Optional normalize changes field names only. |
| geo_quality | {"required":["name"]} | Read-only vector audit, including missing CRS. CSV needs XY fields and source_epsg. |
| geo_osm | {"region":"egypt","categories":["schools","hospitals"],"bbox":[29.38,30.26,30.16,31.34],"sites":true} | Geofabrik ID, WGS84 west/south/east/north. See [provider rules](provider-matrix.md). |
| geo_spatial | {"operation":"count","predicate":"contains"} | Source sites and Areas polygons. Try clip, intersection, extract, join, measure, bbox or extent with bbox. Use single-layer referenced files, import raw CSV first. |
| geo_raster | {"provider":"cover","lat":30,"lon":27} | Single tile. For local GeoTIFF set Source and use {}. |
| geo_hydro | {"region":"af","member":"hybas_af_lev01_v1c.shp","accepted_license":true,"cache":{"download_mb":650},"expanded_mb":2048} | Conditional large archive. Verify licence and exact member before use. |
| geo_cache | {} | Inspect hashes and ages. [Selective removal](offline-cache.md). |

## بالعربي

من قائمة Processing افتح Toolbox وابحث عن «تنزيل الحدود الإدارية». في OPTIONS حط `{"iso":"EGY","level":1,"query":"Alexandria"}` واختار مجلد جديد في OUTPUT واضغط Run. اسحب data.gpkg للخريطة وراجع اسم المحافظة والكود. لو الاسم متكرر استخدم id من نفس المصدر. للبحث عن مصر بالعربي استخدم `{"provider":"ne","query":"مصر"}`. في «قص وتحليل حسب المنطقة» اختار طبقة النقط في SOURCE والمناطق في AREAS بنفس نظام الإحداثيات. استخدم `{"operation":"count"}` وراجع service_count وambiguous. المعلم على الحدود محتاج مراجعة. صفر معالم مسجلة ما يثبتش إن مفيش خدمات.

## Developer contract

geo_catalog (provider metadata, query validation, CRS advice) and geo_store (transport and verified cache) import without Qt. geo_import streams CSV or reads GDAL sources, writes checked GeoPackage and quality statistics. geo_osm decodes native geometries. geo_spatial owns indexing and delegates overlays to Host.native. geo_engine.run orchestrates in a Processing context through the existing pages.collection staging and publication safeguards. geo_algorithm adapts file parameters and bilingual errors. Extend PROVIDERS with the data contract and an approved host, implement its URL builder/reader, require explicit terms where applicable, test malformed responses and document provenance. No AI, background daemon or second scheduler.

Workflow v1 uses the same IDs except cache management is Processing only and local raster is geo_geotiff. Use source relative to the workflow, or $input for batch. Vector results expose layer for downstream maps, analysis and reports. geo_spatial takes layer and areas references in workflows, reuse the layer reference for unary operations. Review the [example](../../examples/global_atlas.json). Presets can request network resources. Keep output locations separate. Resume checks file and output digests and restores data.gpkg. A completed step represents the archived snapshot. Start in a new folder to request new data. Processing owns task dispatch, cancellation and worker-local layers. Host registration and provider removal follow the existing plugin lifecycle.

Dependencies are the QGIS 3.40+ Python environment, native Processing, GDAL/OGR with appropriate drivers (OSM needs 3.7+ and JSON tags), PROJ and Python standard library. No extra pip install. Local formats are GeoJSON, GeoPackage, ESRI Shapefile, FlatGeobuf, standalone KML, CSV and GeoTIFF/COG. Formats combine extension and driver checks. Set layer for multi-layer vectors and member for multi-file ZIPs. Preserve shapefile sidecars. CSV detects UTF BOMs and defaults to UTF-8, set encoding for legacy input. Use repair only to explicitly request valid same-type 2D GEOS repair. Empty or invalid geometries retained in an audit require review. Duplicate checking uses exact WKB and attribute representations. Original attributes are kept. CSV Z is text unless processed through the existing XYZ tool. Raster quality covers metadata, dimensions and georeferencing, not a pixel survey.

### Processing and workflow contracts in 1.9.1

Processing → Toolbox → Survey Tools → Global atlas data. Search by display name or algorithm ID. Set a new folder for every result. The corresponding workflow uses layer and areas from previous steps in place of SOURCE and AREAS. Outputs never replace originals.

- geo_places takes {"iso":"EGY"}. For matching divisions use geo_boundary with {"provider":"ne","iso":"EGY","level":1}.
- geo_local_osm takes one PBF or OSM XML, categories and optional bbox. See provider matrix for filters.
- geo_combine takes two prepared GeoPackages or workflow vector results. Example options follow. Use matching namespaces only for an identical, trusted key system. Leave the default retain policy to preserve both records and inspect conflicts.jsonl. prefer_left or prefer_right coalesces mapped values for shared IDs with a unique preferred record. Both geometries and identifiers remain. Keys are text. Types can be integer, number or text. Missing values stay missing. Original files remain authoritative.
- geo_match uses the same mapping with optional category, address, phone, radius_m (50), fuzzy (0.82), high (0.8). Inspect review.jsonl. No automatic consolidation.
- geo_hierarchy takes children then parents. Map parent on the first and id on the second. Inspect containment and border candidates before adopting links.
- geo_import accepts bounded value-only XY XLSX via GDAL when available. Specify layer for worksheet name, x, y and source_epsg. Store identifiers as text. Export static CSV when the driver is unavailable, formulas need recalculation or expanded workbook exceeds 32 MiB.
- geo_raster accepts local product and an optional single polygon file in AREAS. Local workflow geo_zone takes source and reference file paths. See [grid semantics](../qa/phase4a1/raster-validation.md). Uses the array bindings shipped with GDAL and NumPy.
- Use profile low, balanced, high or custom. See [budgets](../qa/phase4a1/memory-benchmarks.md).

```json
{"mapping":[{"id":"school_code","name":"school"},{"id":"code","name":"label"}],"namespaces":["register","register"],"versions":["2024","2025"],"policy":"retain","target_epsg":4326}
```

من صندوق المعالجة افتح بيانات الأطلس العالمي. اختار مصدرين بصيغة GeoPackage ومجلد جديد. حدّد أسماء حقول الكود والاسم لكل مصدر في الخيارات. استخدم نفس مساحة الأكواد بس لو الاتنين تابعين لنفس السجل الرسمي. راجع ملف التعارضات قبل اعتماد أي نتيجة. في بيانات السكان اختار count للعدد أو density للكثافة.
