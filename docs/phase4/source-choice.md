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

## F7 · Official downloads

Run **Retrieve official census counts** (`surveytools:national_census`).
Select one edition and a new folder. Leave LOCAL empty for HTTPS or
supply the matching original file to work offline.

| Edition | Coverage | Join key |
|---|---|---|
| [US Census Bureau](https://www2.census.gov/programs-surveys/popest/datasets/2010-2019/national/totals/nst-est2019-alldata.csv) | 2010 census, 50 states, DC and Puerto Rico separately | two-digit STATE, e.g. 06 |
| [IBGE SIDRA](https://apisidra.ibge.gov.br/values/t/4714/n3/all/v/93/p/2022) | Brazil 2022, 27 federation units | two-digit D1C, e.g. 35 |
| [INEGI ITER](https://www.inegi.org.mx/contenidos/programas/ccpv/2020/datosabiertos/iter/iter_09_cpv2020_csv.zip) | Mexico City 2020, 16 boroughs | ENTIDAD + MUN, e.g. 09012 |

Outputs include the original file, counts.csv for F5, and source.json
with the publisher, URL, scope, offline flag and checksums. The US table
uses CENSUS2010POP, regardless of the estimates in later columns.
The QA directory qa/phase4c4/f7 contains unchanged copies from the
three publishers above. Acceptance logs distinguish live downloads from
fixture-only runs. File changes require review before a new digest is accepted.

To use with F6, keep the downloaded folder below the catalogue directory.
For reviewed boundaries replace table, table_sha256 and reference with
`"national":"download/states.csv"` (or download/ibge.json or download/iter.zip).
F6 verifies the raw file against the selected scope and allows subsets
with exact official codes. Preserve leading zeros. The built-in Mexico City
boundary ZIP still uses its bundled counts. F7.1 adds the optional paired output below.
Egypt remains on the existing local CAPMAS series.

## F7.1 · Paired boundaries and expanded coverage

Use **Retrieve official census counts** and enable **Include same-year
boundaries** to get a ready-to-open data.gpkg with f6_people. This is an
opt-in download because the Mexico City archive alone is about 83 MB.
The edition fixes both the geographic scope and the census year.

| Edition | Official boundary | Matched records |
|---|---|---:|
| US 2010 | [Census 1:500,000 cartographic file](https://www2.census.gov/geo/tiger/GENZ2010/gz_2010_us_040_00_500k.zip), STATE | 52 |
| Brazil 2022 | [IBGE UF](https://geoftp.ibge.gov.br/organizacao_do_territorio/malhas_territoriais/malhas_municipais/municipio_2022/Brasil/BR/BR_UF_2022.zip), CD_UF | 27 |
| Mexico City 2020 | [INEGI 09mun](https://www.inegi.org.mx/contenidos/productos/prod_serv/contenidos/espanol/bvinegi/productos/geografia/marcogeo/889463807469/09_ciudaddemexico.zip), CVEGEO | 16 |

These are cartographic or statistical polygons. Do not use them for legal
surveying. The exact archive digest, geometry validity, unique codes and
complete one-to-one match are required. The report includes the archive
URL and digest, join field and layer digest. For offline use specify both
LOCAL (the saved raw census file) and LOCAL_ZIP (boundaries.zip) with a
new destination. The downloaded GeoPackage is already joined.

Two further editions support counts only. Leave the boundary option off
and use F6 with separately reviewed polygons where available.

- [ONS TS001](https://www.nomisweb.co.uk/output/census/2021/census2021-ts001.zip)
  covers 331 lower-tier local authorities in England and Wales in 2021.
  GBR level 2 here excludes Scotland and Northern Ireland.
- [Egypt in Figures 2018](https://sis.gov.eg/media/66694/egypt-in-numbers2018.pdf#page=24)
  reproduces the 2017 CAPMAS governorate figures. The plugin exports a
  reviewed transcription (27 EG- codes, total 94,798,827), with no PDF
  parsing. A separate attempt to retrieve the reference publication from
  SIS records document.status and a file digest on success. A failed
  download never substitutes a web page for a census. The CSV digest
  identifies the transcription only. Supplying LOCAL skips all requests.

F7.1 acceptance uses live sources for the three pairs and ONS, compares
each joined feature against the count table and replays saved files offline.
An unavailable required live endpoint can interrupt the world run.
