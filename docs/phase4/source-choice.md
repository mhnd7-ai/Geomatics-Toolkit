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

## F7.2 · Refresh and additional boundaries

In **Retrieve official census counts**, select an edition and a fresh
destination. Enable LATEST for on-demand discovery. Every run checks
the publisher and writes a new snapshot. No background schedule or overwrite.
For exact reproduction disable LATEST and select the recorded edition,
LOCAL and optionally LOCAL_ZIP (now ZIP or GeoJSON).
Inspect discovery in source.json for requested and selected years, catalogue
URL and digest. For Egypt, offline describes the counts, document describes
the independent live PDF request and boundaries describes the vector source.

- USA. The [Census catalogue](https://api.census.gov/data.json) supplies
  decennial PL vintages. Starting at 2010 can advance to 2020. Use
  [resident totals](https://www2.census.gov/programs-surveys/decennial/2020/data/apportionment/apportionment-2020-table02.xlsx)
  and [2020 cartographic boundaries](https://www2.census.gov/geo/tiger/GENZ2020/shp/cb_2020_us_state_500k.zip)
  for the same 52 codes as 2010, omitting AS, GU, MP and VI outside Table 2.
- Brazil. Check [IBGE table 4714 periods](https://servicodados.ibge.gov.br/api/v3/agregados/4714/periodos).
- Egypt. Check the CAPMAS census results catalogue on HTTPS port 8080.
  The reviewed 2017 counts (27 governorates, 94,798,827 residents) were
  checked against [Egypt in Figures 2018, PDF page 24](https://www.capmas.gov.eg:8080/Publication/Pdf/94ce008c-9a6e-4393-b6ce-ae789edb58be.pdf#page=24).
  Verify the PDF digest on download. No runtime PDF parsing. A failed
  document request leaves the labelled transcription available. If discovery
  itself is unavailable, choose the fixed edition.
- Ireland. [CSO F1001](https://ws.cso.ie/public/api.restful/PxStat.Data.Cube_API.ReadDataset/F1001/JSON-stat/2.0/en)
  includes historical census years and 26 counties. LATEST follows a new
  year only under the expected schema with consistent sex and national totals.
  F7.3 supports the 2022 county join. Fixed replay and F6 national files require a reviewed digest.
  Use counts.csv as a reviewed table for a newer snapshot.

Discovery is series-specific. For the US, Brazil and Egypt new unreviewed
editions halt publication. F7.3 adds release checks for ONS and Mexico.
A changed archive digest requires review. Network availability affects world tests.

### Additional joins

- [ONS TS001](https://www.nomisweb.co.uk/output/census/2021/census2021-ts001.zip)
  matches 331 lower-tier local authorities from [ONS December 2021 UK BGC](https://www.arcgis.com/home/item.html?id=7ceb69f99a024752b97ddac6b0323ab0).
  This edition covers England and Wales. Filter on E and W codes before the join.
- For Egypt enable MIRROR explicitly to accept the [third-party ArcGIS copy](https://www.arcgis.com/home/item.html?id=709b155ae9c642a4b8b18c56ccc4d7f1)
  of egy_admbnda_adm1_capmas_20170421. Its 27 codes match the
  [HDX ADM1 table](https://data.humdata.org/dataset/cod-ps-egy).
  The 21 April 2017 validity date and digest are checked. This does not
  establish government custody of the mirror or survey accuracy.
  Map EG01 to EG-C, EG02 to EG-ALX and so on via EG_CODES. Retain original
  PCODEs. For Damietta only, a self-intersection may be repaired with
  makeValid under 1e-10 relative planar area tolerance. See boundaries.repairs.

## F7.3 · Discovery and recovery

Run **Retrieve official census counts**, choose an edition and a new folder.
Enable LATEST for publisher checks and BOUNDARIES for supported regional
layers. No scheduled jobs run. Do not merge UK vintages into a single-year
total. In particular the Scottish first results are rounded to hundreds.

| Edition | Census source | Boundary scope |
|---|---|---|
| Ireland 2022 | CSO F1001 | [CSO county geography](https://services-eu1.arcgis.com/BuS9rtTsYEV5C0xh/arcgis/rest/services/ICWGPII2022_GPIIA05_CO/FeatureServer/0), 26 exact county names mapped to F1001 codes. No income data requested |
| Scotland 2022 | [NRS first results, Table 1](https://www.scotlandscensus.gov.uk/documents/scotlands-census-2022-rounded-population-estimates-data/) | [ONS Dec 2022 BGC](https://services1.arcgis.com/ESMARspQHYMw9BZ9/arcgis/rest/services/Local_Authority_Districts_December_2022_UK_BGC_V2/FeatureServer/0), 32 councils |
| Northern Ireland 2021 | [NISRA MS-A01 LGD](https://www.nisra.gov.uk/system/files/statistics/census-2021-ms-a01.xlsx) | 11 N codes from the ONS 2021 UK layer |

The two new UK scopes use GB-SCT and GB-NIR inside the retrieval tool.
Use the joined GeoPackages directly. F6 ISO3 catalogues cannot distinguish
these subdivision keys.

[UN Demographic Yearbook 2025 Table 3](https://unstats.un.org/unsd/demographic-social/products/dyb/documents/DYB2025/table03.xls)
supplies the national both-sex census column only. DJ and DF refer to
de jure and de facto populations. Consult the table footnotes before comparing.
These are international snapshots without subnational geometry or direct
agency connectors. Years are Saudi Arabia 2022, UAE 2005, Jordan 2015,
Morocco 2024, India 2011, China 2020, Japan 2020, Australia 2021,
Canada 2021, Germany 2022 and France 2021. They may lag current releases.

Discovery checks the Nomis TS001 catalogue for England and Wales, NRS
publication index for Scotland, and [UN census calendar](https://unstats.un.org/unsd/demographic-social/census/censusdates/)
for Northern Ireland, Mexico and the 11 country snapshots. Parenthesized
plans are excluded. These are signals only. If dates disagree, discovery.latest
is null, observed records the signal, and the dated edition is retained with a
warning. No automatic adoption of an unverified release or geographic scope.

Fixed census and boundary files are cached by expected SHA-256 under
the QGIS application data folder survey-tools/atlas-v1/census. After a
transport or digest failure the tool rechecks a cached copy and reports
verified-cache and the failure reason in source.json. A failed catalogue
request can fall back to the selected fixed year with latest set to null.
A missing or corrupt backup stops the export. No fallback reuses a different
year. Downloaded files are limited in size. Delete the census cache folder
when offline copies are no longer needed. This recovery covers census
retrieval, not arbitrary site failures or schema changes.
