# F6 · Select population and official boundaries

In the QGIS Processing toolbox run **Select population and official boundaries**
(`surveytools:select_population_source`). Use a fresh output folder.
Try the [INEGI municipal extract](../../qa/phase4c4/f55/cd.zip) as CATALOG,
ISO MEX, LEVEL 2, YEAR 2020. Leave REVIEWED off. The pinned archive
covers Mexico City only. Expect 16 boroughs and 9,209,944 residents.
See [sources and boundary comparison](../qa/phase4c4f55/README.md).

## Other areas

Use a local JSON catalogue for one study area. Example with placeholder
hashes and publisher names to replace after verification

```json
{"candidates":[{
  "iso":"BRA","level":1,"year":2020,
  "areas":"coverage/data.gpkg","areas_sha256":"replace with SHA-256",
  "authority":"boundary publisher and edition",
  "table":"counts.csv","table_sha256":"replace with SHA-256",
  "reference":"census publisher and source URL"
}]}
```

Keep the audited 4B coverage layer and its metadata together. Use relative
paths under the catalogue directory and lowercase file digests. YEAR must
match the declared boundary edition and the census year. Check REVIEWED
only after verifying the publisher, edition, geographic extent, code definitions,
count method and reference for every local candidate. A digest verifies file
identity only. F6 does not search government portals or establish authenticity.
For EGY level 1 in 2017 with supported EG- codes (e.g. EG-ALX), built-in
CAPMAS totals take precedence and the last three table-related fields can be omitted.

Use F5 CSV columns `code,year,official,worldpop,ghsl,gpw`. Keep leading
zeros and leave unknown counts blank. Include the optional model columns
`worldpop_coverage,ghsl_coverage,gpw_coverage` when coverage is measured.
Without them the operator must verify completeness. Supply aggregated
counts for exactly the polygon codes in the selected year.

Complete official counts win. Otherwise only complete models compete on
the same subset of available official counts using lowest WAPE (MAE if
all reference counts are zero). One model is used for the entire footprint.
Check reference_n and regions before reuse. Even one reference can drive
the result and in-sample fit does not establish predictive accuracy.
Missing references and tied scores disqualify a pair. Different eligible code
sets stop selection. For equal source classes a pinned edition wins,
otherwise unresolved edition ties require manual review.

Open data.gpkg and use f6_people. Inspect selection.json for candidate
decisions, hashes, local file paths and scores. A failed selection returns
a Processing error without publishing a layer.
