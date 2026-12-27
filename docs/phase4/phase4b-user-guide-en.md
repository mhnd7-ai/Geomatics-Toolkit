# Prepare atlas data

Install the experimental ZIP through Plugins → Manage and Install Plugins → Install from ZIP. Open Survey Tools → Global Atlas Generator or the Home shortcut.

1. Offline starts on. Use a local polygon or temporarily turn Offline off, press Load catalog, search and select a country. Choose source and level, press Load, highlight one or more IDs and Add. Use Parent ↓ on a single highlight to drill down. Review spatial candidates individually.
2. Choose a data source. For a reference example use Natural Earth.
3. Tick airports and roads. Use a small area for OSM and inspect category tags.
4. Choose a suitable output EPSG. Use a metre projection for the optional point atlas. A single UTM zone is unsuitable for many large extents.
5. Inspect selected polygons and resolve errors. Dissolve intentionally if overlaps represent one study area.
6. Review buffers and cache. Keep Low memory for large jobs.
7. Choose an unused folder and Prepare Atlas Data. Check complete/summary.json, counts, provenance, exclusions and licences. Empty service counts are not proof of absence. Use new output folders for retries.

![Selection](../qa/phase4b/images/K.png)

[Other controls](interactive-selector.md) · [Map](map-preview.md) · [Offline](performance-settings.md) · [Presets](user-presets.md)

## 1.10.1 experimental review

[Shutdown risk on 3.40.6](../qa/phase4b1/crash-investigation.md). Compare the source edition and overlap percentages before accepting a spatial candidate. On Features, group exact source fields with AND/OR. Review the grouped destinations before running. Retry failed groups into a fresh directory. Do not sum overlapping groups. On HTTP 502 explicitly select an authorized local extract or cached edition and check its date.
