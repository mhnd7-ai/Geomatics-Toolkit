# Phase 3 audit and candidate evidence

Base main c4dc73f (v1.5.0), Debian 13 x86-64. The inventory included 153 tracked files. Review covered the Python engine and shared helpers, QGIS UI and provider, CI workflows, packaging, host boundaries, compatibility, tests and documentation. Media contents, all proprietary host paths and upstream library internals were outside the executable review.

## Findings

| Severity | Finding | Disposition |
|---|---|---|
| High | The original CLI imported a root CSV writer and pyproj, unavailable in a standalone QGIS plugin installation. | Moved the existing runner and writer inside the package. Host CRS validation is injected. The old CLI remains. |
| High | Project-bound defaults in the original tools are unsafe to reuse on a worker. | File-only task, private Processing context, local layers, queued feedback and explicit transform context. Original live-layer command stays on the main thread. |
| High | A new test retained an OGR layer past GDAL shutdown. The process crashed after printing OK. | Assigned reopened verification layers to the test project for deterministic cleanup. Repeated runs exited normally. |
| Medium | Whole-file materialization, duplicate point lists, retention of consumed outputs and boundary-only cancellation. | Incremental reader, 2,048-feature PointZ writes, release matched observations and final references. Check cancellation inside record loops. Peak memory still scales with dataset size. |
| Medium | Plans lacked explicit bounds and cross-file collision checks. | Limit step count and JSON size. Preflight case-insensitive names, reject external relative paths, never overwrite. Filesystem hard links required. |
| Medium | Proposed pyproj floor breaks Python 3.10. Bandit scan of test code also reports four B314 matches in AutoCAD fixture parsing. | Leave dependency ranges unchanged. Test XML inputs are checked-in fixtures. Production CI scan retained. [Dependency report](dependencies.md). |
| Low | Roadmap lagged the released provider. Main-thread scripts and packaged tools duplicated import logic. Existing QgsField calls generate deprecation warnings. | Updated status and shared PointZ loader. QGIS 4 migration is separate. |

No critical finding confirmed by these checks. Source and package versions for AutoCAD are independent. The existing provider's review flags are retained. Automation handles file-backed layers only. Existing 19-action dispatch still relies on indices. GitHub runs pushes, PR and scheduled tests. PR packaging stages checksums. Tag-only draft creation is outside this work.

## Local results

- **PASSED** Before changes, 48 ordinary tests and 28 PyQGIS cases. Final 55 and 35 respectively. CPython 3.12.14 with installed runtime and CI requirements. System Python 3.13 and PyQGIS 3.40.6 with offscreen Qt. Real processing, task manager, native reprojection, GDAL, CSV, memory layers and GeoPackage reads/writes. File choosers and plugin interface in the fixture are simulated.
- **PASSED** Cancellation during CSV writing and in a 50,000-row QGIS worker, nested run rejection, stop/continue, dependency skipping, Arabic paths, direction switching and saved JSON. Reprojection control E 777000.125 N 3456000.5 in EPSG:32635 produced longitude 29.907222957, latitude 31.205325519 with Z 12.75. Cross-check used pyproj, which shares PROJ with QGIS.
- **PASSED** [Portable coverage](coverage.txt) 88% (baseline 86%), workflow 93%, batch 97%. [Separate host coverage](qgis-coverage.txt) 87% including automation 91%, Processing bridge 95%, editor 84% and point loader 78%. Coverage includes imported modules, not all code or child processes.
- **PASSED** Exchange baseline vs final seconds: XYZ 100k 0.762 → 0.722, control 100k 0.817 → 0.837, GGA 150k 1.218 → 1.085. All row checks passed. Ruff F/E9 clean. Bandit production scan with CI -ll -ii thresholds returned no findings. pip check found no conflicts. pip-audit strict reported no known runtime vulnerabilities in [CycloneDX SBOM](sbom.json). [Local Python environment](tools.txt). This excludes system GIS and vendor libraries.
- **PASSED** Package structure, AutoCAD review bundle regression tests and local release staging. [SHA-256](SHA256SUMS.txt). No tag or publication.
- **FAILED then resolved** Temporary package mismatch during development, a changed cancellation callback contract and the native shutdown failure above were reproduced and fixed before the final run.
- **BLOCKED locally** Licensed application execution. **NOT TESTED** manual laptop checks, power loss, full disks and live project editing under load. **SKIPPED** store publication, tag operations and Atlas (outside this PR). Use the [manual checklist](../../batch.md) and the PR checks for Windows and QGIS Desktop CI evidence.

## Benchmarks

One process per row on a shared Linux runner with a 16 GiB memory limit. Elapsed seconds measure workflow execution, peak resident memory is in KiB, CPU seconds include process setup, data generation and verification. Each report row was checked. Single observations are not performance guarantees.

| Matched points | Base seconds / peak / CPU | Candidate seconds / peak / CPU |
|---:|---:|---:|
| 10,000 | 0.169 / 40,240 / 0.304 | 0.191 / 37,960 / 0.296 |
| 100,000 | 2.135 / 122,248 / 2.370 | 1.996 / 99,872 / 2.217 |
| 500,000 | 9.480 / 473,704 / 10.109 | 9.647 / 359,364 / 10.201 |
| 1,000,000 | 20.126 / 870,416 / 21.512 | 19.512 / 665,652 / 20.632 |

| QGIS XY batch | Seconds | Peak KiB | CPU s |
|---|---:|---:|---:|
| 1 × 10,000 | 0.194 | 191,508 | 1.123 |
| 1 × 100,000 | 1.768 | 243,796 | 2.777 |
| 1 × 500,000 | 8.530 | 458,904 | 10.597 |
| 1 × 1,000,000 | 17.267 | 729,628 | 20.801 |
| 10 × 10,000 | 1.668 | 191,632 | 2.597 |

Run from the repository root in Linux. Copy the portable benchmark to a separate base checkout for comparison. The base had no comparable QGIS batch runner.

```sh
python -m coverage run --omit='test_*.py,*/test_*.py,tests/*' -m unittest discover -v
python -m coverage report -m
QT_QPA_PLATFORM=offscreen /usr/bin/python3 tests/qgis_workflows.py
python tests/large_exchange.py
python tests/workflow_benchmark.py 1000000
QT_QPA_PLATFORM=offscreen /usr/bin/python3 tests/qgis_benchmark.py 10000 10
```
