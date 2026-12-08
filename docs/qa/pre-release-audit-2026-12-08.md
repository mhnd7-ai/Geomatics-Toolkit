# Pre-release audit — proposed v1.1.2

## Evidence levels
| Level | Meaning | Status |
|---|---|---|
| **Executed locally** | Pure-Python tests (`python3 -m unittest discover`) | 52 tests passed on the audit machine; QGIS not available there |
| **Executed in CI** | `tests/qgis_workflows.py` and the Desktop run in `qgis/qgis:3.44.16-noble` | See the pull request checks; results are recorded there, not here |
| **Simulation** | Patched file dialogs; modal dialogs driven by `QTimer`/`QTest`; offscreen display | Used by the QGIS tests; not a substitute for manual use |
| **User-reported** | All nine tools passed manual scenarios on QGIS 3.44.16 for Windows; PDF export a preliminary smoke test | Not verified by this audit |
| **Not tested** | QGIS 3.40 runtime, QGIS 4/Qt6, AutoCAD, Civil 3D, ArcGIS Pro, PIX4Dmapper, Metashape | No environment available |

## Mathematics
Independent oracles: Krüger n-series UTM, Simpson meridian arc, exact rational shoelace, `pyproj.Geod`, local ellipsoidal rectangles. No discrepancy beyond the stated tolerances.

## Findings
- No eval/subprocess/network use in plugin runtime code.
- CSV export can carry spreadsheet formulas if an id begins with `=`, `+`, `-` or `@` (low risk; documented only).
- Raster vertical datum and units are unknown to QGIS; the DEM tool relies on a confirmation checkbox.
- Area and length use WGS84 geodesics, not a planar projection; results differ from projected-CRS areas.
- Docs mix Egyptian-dialect and Modern Standard Arabic; the interface is MSA.

## Publishing status
Main already carries the publication metadata (email, homepage, repository, tracker, tags) from PR #6 and package-layout tests from PR #7/#8. This PR only bumps `version` to 1.1.2 and adds a changelog line. `supportsQt6` is deliberately not set (QGIS 4/Qt6 untested). The plugin ZIP is built by `scripts/build_plugin.py` in CI; attaching it to a release is a maintainer step.

## Recommendation
Release **1.1.2** (patch: performance, validation, API modernisation, no feature removal) after the CI checks pass and the maintainer approves. Not merged, not released.
