# Phase 4C.4-F8.2 · Health services

In QGIS Processing → Global atlas data use **Discover health indicators** (surveytools:health_tables) for tables and **Map health service coverage** (surveytools:health_services) for polygons.

## Country observations

Enter comma-separated ISO alpha-3 codes such as EGY,JPN,BRA,AUS,USA and a calendar year. Year 0 chooses the latest observation independently per series from the preferred provider. Check years before comparing. The tool reads the [WHO GHO catalogue](https://ghoapi.azureedge.net/api/Indicator) and resolves unambiguous English titles including units. When the index is unavailable it tries the known WHO IDs HWF_0001/2, HWF_0006/7 and WHS6_102. Counts are medical doctors and combined nursing and midwifery personnel. Densities include these two groups and hospital beds per 10,000 residents.

For missing rates the [World Bank](https://data.worldbank.org/indicator/SH.MED.PHYS.ZS) series SH.MED.PHYS.ZS, SH.MED.NUMW.P3 and SH.MED.BEDS.ZS are alternative observations converted from per 1,000 by multiplication by ten. Definitions, revisions and covered staff can differ. The tool identifies the provider on each row. No headcounts are inferred. A country value is never assigned to its subdivisions.

## Malaysian public beds

Select Malaysia states instead of Countries. ISO is ignored. [Malaysia Ministry of Health](https://data.gov.my/data-catalogue/hospital_beds) state and federal territory year-end totals are checked against the national public-sector total. The official CSV and alternative government JSON endpoint share a publisher. Population uses [DOSM](https://data.gov.my/data-catalogue/population_state) same-year all-age, both-sex, overall estimates in thousands, converted to people. CC BY 4.0. Without a matching denominator the count survives and the rate stays blank. Optional target is beds per 10,000.

Both modes write health.csv and health.json. Inspect missing pairs, request failures, selected URLs, retrieval times, cache status and SHA-256 before reuse. The shared cache supports retries, cooldown, integrity checks and offline replay within the default 30-day lifetime. Offline does not fetch missing observations. An empty result fails. A partial response carries a warning.

## Health maps

Select source.json from a trusted F7 census package with boundaries. For US 2010 or 2020 enable automatic discovery and partial coverage. [Census County Business Patterns](https://www.census.gov/programs-surveys/cbp.html) archives are byte-pinned for these years. The state series cover 50 states and DC. Puerto Rico remains NULL. The employer establishment measures use NAICS 622 hospitals, 6214 outpatient care centers and 446110 pharmacies and drug stores, legal form total only. These measures are not comprehensive facility registers or point locations.

For other F7 scopes supply a reviewed local [F8.1 catalogue](indicators.md). Use health/count and these ID and unit pairs:

| Unit | IDs |
|---|---|
| sites | hospitals, outpatient_centers, pharmacies_drugstores, clinics, pharmacies |
| people | doctors, nurses, nurses_midwives |
| beds | beds |

Automatic US candidates precede local alternatives for their IDs. Disable AUTO for local-only analysis. Keep definitions consistent. Declared official status is not independently authenticated. Each measure uses one matching source. Partial coverage requires explicit approval. Example training catalogue for Egypt 2017 with partial coverage:

```json
{"targets":{"clinics":1.25},"indicators":[
  {"domain":"health","id":"clinics","unit":"sites","measure":"count","sources":[
    {"scope":["EGY",1,2017],"publisher":"Training","kind":"synthetic","reference":"Example only",
     "unit":"sites","measure":"count","values":{"EG02":20,"EG01":0}}
  ]}
]}
```

Open data.gpkg and style f8_clinics_rate or f8_clinics_balance. Preserve indicators.json for evidence and missing codes. For a population P above zero, rate is 10,000 × count / P. Optional signed balance is count minus the ceiling of target × P / 10,000. Negative means shortfall, positive means surplus against the supplied scenario only. No universal target is assumed. Missing counts and absent or zero denominators yield NULL rates and balances.

For this experimental build the email field is a non-deliverable placeholder. Use the [issue tracker](https://github.com/mhnd7-ai/Geomatics-Toolkit/issues) for support. Set a monitored project address before a registry release.
