# F8.2.1 · Health access atlas

In Processing run `surveytools:health_access_atlas`. Pick a matching ISO3 country and polygon layer (governorates, districts or other areas), a unique label column and a new folder. Enable Arabic for Arabic sheets. KINDS accepts a comma-separated selection of hospital, clinic, pharmacy, doctors, dentist, health_post, ambulatory, residential and treatment_center. A blank selection includes all available types.

## Which data are used?

* Canada uses the pinned Statistics Canada ODHF v1.1 historical release. USA uses New York State DOH hospital and diagnostic/treatment centre records only. For other US jurisdictions use OSM supplementation and check coverage before interpreting results.
* Egyptian CAPMAS health bulletin metadata, Ministry hospital directory names and NHS Scotland hospital codes are separate references. They never supply guessed coordinates. The Egyptian CPAS motorised travel surface is catalogued separately. No large surface download is implicit.
* OSM is enabled by default. HDX discovery checks country, publisher and resource. A missing HOT catalogue can use its canonical country archive. If no usable HOT extract is returned the engine tries Healthsites. Both derive from OpenStreetMap, so agreement is not independent verification. © OpenStreetMap contributors, [ODbL](https://www.openstreetmap.org/copyright). Check each receipt and provider terms before redistribution.
* Cache-only mode needs a previous successful fetch. The existing bounded cache, validation, retry limits and cooldowns apply. The download cap is 40 MiB per resource. Inspect failures even on successful runs. The tool stops if no usable coordinates remain. Coverage varies by country. An unmapped facility is not evidence of absence.
* OSM polygon interiors are representative locations, not entrances. No satellite footprint is assigned a medical function. Repeated ids are consolidated and conflicting coordinates rejected. A same-type cross-source name match within 20 m keeps the earlier registry point. Review the duplicate log for ambiguous names.

## Reading the outputs

health.pdf has one page per polygon. Counts exclude boundary points. Overlapping polygons can count a site twice. sites.geojson includes interior sites and nearest references, which can lie outside the area. radii.geojson shows geodesic circles. access.json records source receipts, failures, categories, duplicate decisions, origins and distances. Check the register scope and vintage separately from the boundary year.

Minutes use WGS84 distance from one interior point at a constant scenario speed (default 5 km/h). This ignores roads, traffic, capacity and population distribution. Optionally supply a georeferenced single-band travel-time raster in seconds. Its independent sample at the same origin is returned as model_minutes. Check its mode, destination class and year before comparison.

## Acceptance

qa/phase4c4/host.py --world exercises six city windows, a synthetic 600-second raster and offline replay over 27 Egyptian governorates, 26 Irish counties and 32 Scottish councils. Locations and boundary vintages can differ. No historical service counts are implied. A separate local fault injection blocked the HOT Egypt download and recovered 1,906 Healthsites records before clipping. The Egyptian ministry returned HTTP 503 during the local probe.
