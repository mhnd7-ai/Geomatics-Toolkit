# Automated and integration results

Scope | Status | Evidence
---|---|---
Standalone Python 3.12.14 | PASSED 86, 0 failed or skipped | [unittest](unit.txt), including package equality, legacy kits, CAD packaging, interrupted transfer, HTTP failures, archive traversal, cancellation, simulated storage failure and cache locking
PyQGIS Linux 3.40.6 / Python 3.13 | PASSED 77, 0 failed or skipped | [integration](host.txt), including provider registration, actual Processing execution, CSV and spatial operations, generated KML, FGB, Shapefile, GeoJSON ZIP, TIFF and GPKG, Unicode, GDAL XML fixture, fixture boundary discovery, cache deletion and batch
QGIS Desktop fresh profile, 150% Xvfb | PASSED 77 repeated, 0 failed or skipped | [installed ZIP](desktop.txt), [exit status](cycles.txt), legacy kits, menus, provider reload and removal
Tk | PASSED 1 | [window](window.txt)
Large exchanges, package rehearsal and static checks | PASSED | [checks](checks.txt), [security](security.txt)
Network | PARTIAL | [actual public responses](sources.txt), [Alexandria](alexandria.md). HTTP mocks only exercise behavior, not availability.
Windows QGIS on owner hardware | DEFERRED | Phase 4G

Commands from repository root: python -m unittest discover -v, QT_QPA_PLATFORM=offscreen /usr/bin/python3 tests/qgis_workflows.py, xvfb-run -a /usr/bin/python3 tests/field_exchange_window.py, python tests/large_exchange.py, python scripts/build_plugin.py dist and QT_SCALE_FACTOR=1.5 bash tests/desktop_cycles.sh 1. Desktop means the actual Linux application under a virtual display and a ZIP extracted into an empty profile, not interactive Plugin Manager installation. A concurrent run timed out at 90 seconds during legacy kit verification with a temporary SQLite open diagnostic. The isolated rerun used the same limit, finished in 40 seconds and exited 0 without the SQLite diagnostic. Contention remains a risk.

[Combined statement report](combined.txt) measures 5616 / 6250 statements (89.86%, displayed as 90% rounded). [Standalone](coverage.txt) and [PyQGIS](qgis-coverage.txt) exclude live probes and Desktop. [Tools](tools.txt). An early targeted test printed OK but exited 139 after retaining an OGR layer through exception tests. Explicitly releasing the test layer before negative paths resolved the exit. Other fixes included unlimited OSM text fields, multi-geometry output promotion, replacing a non-bound geometry API and applying spatial filters after OSM assembly.

### Windows CI follow-up

The [push](https://github.com/mhnd7-ai/Geomatics-Toolkit/actions/runs/50749491085) and [PR](https://github.com/mhnd7-ai/Geomatics-Toolkit/actions/runs/50749549997) Windows jobs at 1fd6ec7 failed test_archive. ZipFile.writestr normalizes a Windows backslash during construction. The test now inserts the exact hostile name into both raw ZIP headers and verifies the fixture's orig_filename before extraction. The reader rejects normalized or truncated names, including embedded NULs. All original rejection assertions remain. The package was rebuilt. See PR #42 for final CI status.

The rebuilt ZIP subsequently ran the Desktop suite twice, with 77 cases and exit 0 in 44 and 45 seconds. The 44-second run repeated the temporary SQLite warning. Test teardown now explicitly stops preview rendering before deleting its fixture. See desktop.txt for the final run. The hardened ZIP reader also extracted the previously downloaded HDX and Natural Earth samples.
