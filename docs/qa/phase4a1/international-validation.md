# Regional exercises

LIVE END-TO-END VERIFIED for the sampled **geographic place** workflow in each row. Natural Earth 10m Admin 1 and populated places were fetched once from the official distribution, then reused across countries. geoBoundaries supplied level discovery separately. No fresh request per country or fabricated facilities. See [distribution hashes](providers.txt), [observations](regions.jsonl) and [script](../../../qa/phase4a1/world.py).

The smallest suitable valid region with a contained place was sampled. Each run produced GeoPackages, metadata, counts, duplicate review and one atlas page. The second run enforced offline mode and compared all returned fields except timing, memory and mode. The selected working CRS is listed. Time includes coverage instrumentation, excludes initial shared downloads. RSS is a cumulative process peak, not per-country incremental memory. Invalid refers to the source division inventory. Invalid shapes are excluded from sample eligibility. Scoped NE identifiers and hashes identify the snapshots. Populated places are cartographic examples only. No claim about national completeness, service access or geodetic suitability for every purpose.

ISO | Sample | Catalog levels | NE ADM1 / invalid | Contained places | EPSG | Seconds / offline | Peak KiB | Replay
---|---|---|---|---|---|---|---|---
EGY | Luxor | ADM0, ADM1, ADM2 | 27 / 0 | 1 | 32636 | 2.114 / 2.023 | 222868 | PASSED
SAU | Jizan | ADM0, ADM1, ADM2 | 13 / 0 | 1 | 6933 | 1.573 / 1.345 | 233200 | PASSED
ARE | Umm Al Qaywayn | ADM0, ADM1 | 9 / 0 | 1 | 32640 | 1.524 / 2.065 | 242568 | PASSED
ITA | Trieste | ADM0, ADM1, ADM2, ADM3, ADM4 | 110 / 0 | 1 | 32633 | 1.919 / 1.891 | 252480 | PASSED
DEU | Bremen | ADM0, ADM1, ADM2, ADM3 | 16 / 0 | 2 | 32632 | 1.86 / 1.916 | 262524 | PASSED
USA | District of Columbia | ADM0, ADM1, ADM2 | 51 / 0 | 1 | 32618 | 2.06 / 2.525 | 273192 | PASSED
BRA | Distrito Federal | ADM0, ADM1, ADM2 | 27 / 1 | 1 | 6933 | 2.69 / 1.878 | 283936 | PASSED
JPN | Kagawa | ADM0, ADM1, ADM2 | 47 / 0 | 1 | 32653 | 1.688 / 1.687 | 294084 | PASSED
AUS | Australian Capital Territory | ADM0, ADM1, ADM2 | 11 / 0 | 2 | 32755 | 1.691 / 2.085 | 303832 | PASSED
ZAF | Gauteng | ADM0, ADM1, ADM2, ADM3, ADM4 | 9 / 0 | 5 | 32735 | 1.43 / 1.796 | 313504 | PASSED
IDN | Jakarta Raya | ADM0, ADM1, ADM2 | 33 / 0 | 2 | 32748 | 1.771 / 2.108 | 323188 | PASSED
FJI | Central | ADM0, ADM1, ADM2, ADM3, ADM4 | 5 / 0 | 1 | 32760 | 1.479 / 1.165 | 332912 | PASSED
