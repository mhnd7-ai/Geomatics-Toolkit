# F5.5 · Mexico City census boundary review

Use Compare population counts by year with [inegi.csv](inegi.csv) as TABLE
and [gaul.csv](gaul.csv) as BASELINE. Both tables use the same native 2020
rasters and the same fractional pixel intersection code. The only changed
input is the boundary layer. The earlier F5.4 GAUL numbers used Earth
Engine reductions, so this experiment recalculates both sides locally.

| Model | Complete on both editions | GAUL 2015 MAPE | INEGI 2020 MAPE | GAUL WAPE | INEGI WAPE |
|---|---:|---:|---:|---:|---:|
| WorldPop | 4 | 61.85% | 6.24% | 59.11% | 5.95% |
| GHSL | 16 | 37.63% | 14.07% | 34.16% | 12.97% |
| Adjusted GPW | 16 | 38.47% | 4.81% | 32.99% | 4.93% |

The strict four-way intersection across both editions is 09008, 09009,
09012 and 09014. On these four only, MAPE fell from 61.85 to 6.24%
(WorldPop), 60.97 to 14.33% (GHSL) and 58.69 to 1.75% (GPW).
The new edition alone has six complete boroughs. WorldPop is partial
in ten. No missing counts were imputed. For Tlalpan (09012) GPW changed
from about 176,500 to 702,741 against 699,928 residents. These are local
discrepancies, not independent validation or a global ranking. The comparison
does not distinguish cartographic differences from legal boundary changes.

## Reproduction

1. Use the [INEGI census 2020 city archive](https://www.inegi.org.mx/contenidos/productos/prod_serv/contenidos/espanol/bvinegi/productos/geografia/marcogeo/889463807469/09_ciudaddemexico.zip) as cd.zip.
   catalogos/contenido.pdf identifies the census closing edition.
   The archive SHA-256 is 685b912f5458138a70726cff41aff828473e14264c43289d3b21f86a9df00320.
   The test subset contains the unmodified 09mun shapefile components only.
   Join CVEGEO to the [INEGI census totals](../phase4c4f54/README.md)
   by state and municipality, preserving leading zeros. The 16 totals sum
   to 9,209,944. GAUL names are crosswalked explicitly in official55.py.
2. Run [download.js](download.js) in Earth Engine. Save wp.npy, gh.npy,
   gp.npy and gaul.geojson beside cd.zip. Check the printed affine transforms
   against [native.py](native.py) before use. The window spans both editions.
   Sources are WorldPop, JRC GHSL R2023A, CIESIN GPWv4.11 adjusted to UN WPP
   and FAO GAUL 2015. See [dataset links](../phase4c4f53/README.md).
3. From the repository root run the commands below using QGIS Python with
   the repository on PYTHONPATH. Use a fresh output folder.

```sh
python docs/qa/phase4c4f55/native.py INPUT
python qa/phase4c4/official55.py INPUT docs/qa/phase4c4f54/boroughs.csv OUTPUT
```

CI remeasures GPW using the official polygons, checks the three paired CSV
results and tests a projected window. The other country and regional checks
exercise software behavior, not a new census boundary audit.

The first QGIS 3.44 run differed by more than the one-person reproducibility
threshold for GPW. The test now pins the PROJ pipeline observed on the
Debian 13 build for INEGI 09mun to EPSG:4326 and checks a reference point.
This is a fixture-specific convention for reproducibility. It does not
establish survey-grade datum accuracy or override user project transforms.
