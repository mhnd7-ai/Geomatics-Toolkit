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

## F5.1 · Same-year sensitivity check

Run matched2020.csv on both QGIS builds. The five inland entities use
the same Natural Earth geometries for all three grids and INEGI references
as above. Reuse the corresponding observed 2020 totals in coverage.csv.
For GHSL use [ArcGIS GHSL 2020](https://www.arcgis.com/home/item.html?id=43f0081dde58442b9da8cd03fc53b72d)
at native level 10, ImageServer/tile/10/row/column. Mosaic the union of
the five bounding box tile sets (153 LERC tiles, 256 px each), retain
validity masks and apply the same fractional cells method. This is a
third-party mirror. All tiles retrieved, but valid cells occupy only
8.81–49.70% of polygon area. The mask may encode uninhabited land.
It cannot independently establish that all masked counts are zero.

Strict four-way n = 0. Scenario n = 5 assumes zero outside valid cells.
Bounds allow any nonnegative missing population, holding valid sums fixed.

| Model | Scenario MAPE | Scenario WAPE | Minimum possible MAPE |
|---|---:|---:|---:|
| WorldPop | 6.9131% | 8.9180% | 4.6981% |
| GHSL | 8.5496% | 14.8395% | 0.5748% |
| GPW adjusted | 4.7188% | 9.2131% | 4.7188% |

Same nominal year does not ensure identical enumeration dates. The
scenario is sensitive to masks and the metric, with no definitive winner.

## F5.2 · Testing the mask assumption

The [2025 GHSL tile distributed by WFP](https://data.source.coop/wfp/jrc-ghsl-pop/r2023/GHS_POP_E2025_GLOBE_R2023A_4326_3ss_V1_0_R4_C19.tif)
and the [2025 ArcGIS mirror](https://www.arcgis.com/home/item.html?id=9778e7bddfdc4b7889fd2f385e8346f0)
differ around Luxembourg. Decode native LERC level 10 rows 182–185,
columns 870–874 with validity flags, mosaic without interpolation and run
`python qa/phase4c4/mask_audit.py reference.tif mirror.vrt`. Match product,
units and epoch before running. The script checks grid registration.

Of 1,310,720 cells, 1,151,426 were masked in the mirror. The reference
contained 989,091 zeros and **162,335 positive fractions** in those cells,
with maximum 0.999978 and sum 44,196.90 people across the full rectangle.
All shared cells matched to relative tolerance 1e-6 and absolute tolerance
1e-7. Within the Natural Earth country polygon alone, the reference sum
was 665,487.73 versus 649,667.31 observed in the mirror, a gap of 15,820.42.
Do not apply this difference to other grids or epochs. The direct JRC
2020 endpoint redirected to maintenance. This test does not establish
2020 mask semantics. No automatic zero replacement or correction is applied.

### National comparisons for 2020

[countries2020.csv](countries2020.csv) uses the F5 extraction method with
Natural Earth ADM0_A3 and the F5.1 2020 GHSL mirror. WorldPop uses the
country directory and lowercase country filename for each ISO3 code.
NASA GPW requests use 120 pixels per degree, with west/south/east/north
bounds 5/49/7/51 for LUX, 9/47/10/48 for LIE and 103/1/105/3 for SGP.
References are [Eurostat January totals](https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/demo_pjan?lang=en&sex=T&age=TOTAL&geo=LU&geo=LI&time=2020)
and [SingStat total population](https://tablebuilder.singstat.gov.sg/api/table/tabledata/M810001?timeFilter=2020).
Keep these national series separate from Mexican states. Reference dates,
country sizes, shorelines and boundaries can affect discrepancies.

Strict four-way n = 0. GPW alone has two complete national observations.
If masked cells are assigned zero, n = 3 and MAPE is 18.2709% WorldPop,
1.8411% GHSL and 9.6320% adjusted GPW. These scenario errors do not
support a ranking. Both QGIS jobs replay the measured CSV and synthetic
mask tests. The raster downloads and real cell audit ran locally.
