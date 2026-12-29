# F5.3 · Earth Engine 2020 population totals

Run [extract.js](extract.js) in the [Code Editor](https://code.earthengine.google.com/).
The live runs used [GHSL](https://developers.google.com/earth-engine/datasets/catalog/JRC_GHSL_P2023A_GHS_POP),
[adjusted GPW](https://developers.google.com/earth-engine/datasets/catalog/CIESIN_GPWv411_GPW_UNWPP-Adjusted_Population_Count)
and [WorldPop](https://developers.google.com/earth-engine/datasets/catalog/WorldPop_GP_100m_pop).
All four WorldPop country filters returned one image each.
Use FAO GAUL 2015 level 0 and level 1. Identify Distrito Federal by country
as well as name. The Brazilian row belongs only in regions.csv.
Each source uses its own native projection and weighted boundary cells.
The denominator is the sum of unit weights over the same polygon.
A masked cell contributes nothing to the observed sum and reduces valid
weight. Coverage describes the raster mask, not demographic accuracy.

Open each CSV separately in Compare population counts by year. After the
six original fields, supply valid and total weights per product in model
order. Leave the count and both weights blank for an absent source.
The tool computes fractions and lists full counts under complete_counts.
Reference counts and dates are from the [F5 evidence](../phase4c4f5/README.md).
These are fresh reductions on GAUL, not corrections to Natural Earth totals.

| File | Full GHSL observations | Reference | GHSL MAPE | GHSL WAPE |
|---|---:|---|---:|---:|
| [countries.csv](countries.csv) | 3 | Eurostat and SingStat | 2.2074% | 2.4033% |
| [mexico.csv](mexico.csv) | 5 | INEGI census | 10.9088% | 14.8243% |
| [regions.csv](regions.csv) | 6 | No reference supplied | — | — |

GHSL valid weight equals total weight in all 14 areas. GPW is partial for
Singapore and WorldPop is partial in all eight comparisons. Strict four-way
n = 0. No imputation or ranking. GAUL boundaries and reference definitions
may differ. The editor returned zonal sums, not GeoTIFFs. QGIS CI replays
the checked-in results offline and does not need Google credentials.
