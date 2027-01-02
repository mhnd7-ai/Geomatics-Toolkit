# F8.2.6-A local verification

Base c149e8e, v1.10.1 Experimental. [Data and reproduction commands](../../phase4/coverage826.md).
Provider downloads ran in successive passes against an initially empty cache. All 227 final source
receipts have hashes. No failed routes in that capture. Replaying with --offline --reports
yielded byte-identical matrix and gap files. Network checks cover the country set through
shared sources and 195 optional HOT summaries. They do not test all office websites.

| Check | Observed result |
|---|---|
| python -m unittest discover -v | 199 passed, including seven new tests |
| Extracted ZIP, Linux QGIS 3.40.6, tests/qgis_workflows.py | 99 passed |
| Extracted ZIP, qa/phase4c4/host.py | Offline checks completed, exitQgis returned |
| Fresh profile, Xvfb Desktop tests/qgis_desktop.py | 99 passed, reload and unload passed, exit 0 |
| qa/phase4c4/check826.py --reports --offline | Processing passed from extracted package and populated cache, exit 0 |
| Local lead smoke tests | Synthetic GeoPackage, XLSX and PNG scan with Tesseract found hospital text. Jordan PDF returned 197 candidate lines |
| python -m bandit -r survey_tools -ll -ii | Exit 0 |
| Ruff on seven new source and test modules | Clean |
| Two independent ZIP builds, byte comparison and unzip -qt | Passed |

Python 3.12 and system Python builds matched. SHA-256 values follow.

```
a3860da0dabf2f8114c1c9df2c7554cc5d3a1c33759713581b47dce61768de93  survey_tools-1.10.1.zip
8399911c5674bd800ebda86cfedecfcf6b5971d106f972bc1090e7b4fa985327  matrix.csv
769424530f285c8804b7ce6fe77f11bd338b985f22a0ea8348583ada4f1c963a  gaps.csv
```

Initial packaging assertions detected a stale ZIP after code formatting (two failures and
two errors). Rebuilt and repeated the full suite. A concurrent offline verification
during another replay returned only the Egyptian bundled snapshot with unavailable
routes. The cache fails fast on main-thread lock contention. This degraded run is
excluded from successful geographical evidence. The new check requires positive
regional evidence for every sample. The isolated repeat printed these row counts.

```
3.40.6-Bratislava
F8.2.6-A regional rows {'EGY': 27, 'IDN': 114, 'FRA': 27, 'USA': 56, 'BRA': 27, 'AUS': 8, 'NGA': 3188} live failures []
F8.2.6-A indicators {'population': 195, 'beds_per_10000': 191, 'doctors': 192, 'nurses_midwives': 192, 'primary_ger_pct': 193, 'hospitals': 68}
```

Counts are indicator rows. Do not add across categories. On CI the two Thematic
acceptance jobs call the same checker from access821.py with live sources and without
HOT summaries. Inspect the actual job logs for the PR head before attributing results
to QGIS 3.44.16. No Windows or physical acceptance claim.
