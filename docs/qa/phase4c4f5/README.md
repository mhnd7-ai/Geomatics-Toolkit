# Regional population checks · F5

Use paired.csv in Compare population counts by year. coverage.csv preserves
the partial WorldPop sums separately. All estimates are people. These are
small convenience samples with no general ranking. National totals and
subnational totals are not pooled in the scores below.

| Comparison | n | Bias | MAE | RMSE | MAPE | WAPE |
|---|---:|---:|---:|---:|---:|---:|
| Adjusted GPW 2020 vs Mexican census | 9 | +149725 | 463532 | 771436 | 6.0184% | 8.4889% |
| GHSL 2025 projection vs Eurostat, BE and LU | 2 | -63133 | 63133 | 78497 | 1.6705% | 1.0049% |

The samples differ in year, geography and reference. The Dutch footprint
was 99.4994% covered and excluded. WorldPop coverage in Mexico was
99.25–99.86%. In eight of nine states even the partial sum exceeded the
census. Assuming nonnegative missing counts, mean max(0, observed minus
census) / census is 7.8735%. This lower bound on absolute percentage
discrepancy is not a point estimate. No complete four-source match.
The Mexican GHSL column is a later projection, not scored against 2020.

## Reproduction

Use [Natural Earth 10m](https://naturalearth.s3.amazonaws.com/10m_cultural/ne_10m_admin_1_states_provinces.zip)
iso_3166_2 codes in coverage.csv (MX-DIF denotes Mexico City) and
[country](https://naturalearth.s3.amazonaws.com/10m_cultural/ne_10m_admin_0_countries.zip)
ADM0_A3 LUX, BEL and NLD. Apply PopulationGrid.estimate on native WGS84
grids with fractional edge weighting. No interpolation of missing cells.

- [INEGI ITER](https://www.inegi.org.mx/contenidos/programas/ccpv/2020/datosabiertos/iter/iter_00_cpv2020_csv.zip)
  POBTOT for MUN 000 and LOC 0000, entities 01,09,11,13,15,17,21,22,29 in table order.
- [WorldPop unconstrained 2020](https://data.worldpop.org/GIS/Population/Global_2000_2020/2020/MEX/mex_ppp_2020.tif).
- [NASA adjusted GPW Rev11](https://gis.earthdata.nasa.gov/portal/rest/services/gpw-v4/gpw_v4_population_count_adjusted_to_2015_unwpp_country_totals_rev11/ImageServer)
  exportImage bbox -106,17,-96,26, EPSG 4326, size 1200 by 1080, time 1593576000000,
  nearest neighbour, F32 TIFF with NoData -9999.
- [JRC GHSL via WFP](https://source.coop/wfp/jrc-ghsl-pop) 2025 3ss
  R7/R8 C8/C9 mosaic and R4_C19.
- [Eurostat demo_pjan](https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/demo_pjan?lang=en&sex=T&age=TOTAL&geo=BE&geo=LU&geo=NL&time=2025)
  total population on 1 January. Official series, not a new census.

Reference dates and boundary editions can differ. Shared census inputs
mean these comparisons do not independently validate model accuracy.
