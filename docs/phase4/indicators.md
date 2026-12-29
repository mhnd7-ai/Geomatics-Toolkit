# Phase 4C.4-F8.1 · Multi-domain indicators

QGIS 3.44.16 is recommended. QGIS 3.40.6 remains supported with continued shutdown testing. The plugin is experimental.

1. In Processing → Global atlas data, run **Retrieve official census counts** with same-year boundaries. Keep source.json beside data.gpkg. Use a trusted export. Hashes detect accidental changes but cannot authenticate a replaced report.
2. Review local sources and prepare one UTF-8 JSON catalogue. Match codes to the **polygon key** in source.json, including leading zeros. In Egypt the Alexandria polygon code is EG02. The census table uses EG-ALX instead.
3. Run **Join indicators across domains** (surveytools:multidomain_indicators). Select source.json, the catalogue and a new output folder. Enable partial coverage for this synthetic example. The default requires every polygon to have a value.
4. Open data.gpkg and style f8_clinics or f8_schools. Retain indicators.json alongside the map for publisher, scope, hashes, selected candidate index (zero-based), rejected alternatives and missing codes. Source classification is user-declared. Check it before publication.

## Synthetic example for the 2017 Egypt package

```json
{
  "indicators": [
    {
      "id": "clinics", "domain": "health", "measure": "count", "unit": "sites",
      "sources": [
        {"publisher": "Training", "reference": "Exercise 1", "kind": "synthetic",
         "scope": ["EGY", 1, 2017], "measure": "count", "unit": "sites",
         "values": {"EG01": 0, "EG02": 5}}
      ]
    },
    {
      "id": "schools", "domain": "education", "measure": "count", "unit": "sites",
      "sources": [
        {"publisher": "Training", "reference": "Exercise 2", "kind": "synthetic",
         "scope": ["EGY", 1, 2017], "measure": "count", "unit": "sites",
         "values": {"EG01": 8, "EG02": null}}
      ]
    }
  ]
}
```

Scope is [country or territory, administrative level, census year]. For each indicator use the same definition across candidates. No conversions or temporal interpolation occur. Use count for nonnegative integers, percent for 0–100, and number for signed quantities. Numbers are finite doubles bounded by 2^53−1 in magnitude. Omitted codes and null mean missing. Zero is a measurement.

Candidates must match scope, unit and measure and contain only known codes. Within accepted candidates the declared order of preference is official, other, synthetic, then greater coverage and finally catalogue order. Partial mode can therefore prefer incomplete official data. Sources are never spliced. Only include alternatives you permit. If no candidate qualifies for any requested indicator, the whole export stops before publication.

The local catalogue accepts 1–32 indicators, 1–16 candidates each and at most 16 MiB. Use distinct lowercase ASCII identifiers starting with a letter, up to 30 characters including digits and underscores. Keep references free of credentials. This step works offline on F7 boundary packages. It does not fetch or certify sector datasets.
