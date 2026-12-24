# Reproducible checks

- Run python -m unittest discover, then tests/qgis_workflows.py with QGIS Python. [Combined coverage](combined.txt), [host](host.txt), [release checks](checks.txt), [Desktop log](desktop.txt), [cycles](cycles.txt) and [package](package.txt).
- [Geographic procedures](../../../qa/phase4b/) use provider caches and separately acquired public data. See [regional rows](regions.json), [integrity](integrity.json), [country table](country-coverage-matrix.md), [hierarchies](edges.txt), [archive probes](download.txt), [alternatives](simplelog.txt), [BBBike hashes](extracts.txt).
- [Widgets](gui.json), [replay](replaylog.txt), [screens](screenshot-gallery.md), [display log](screenlog.txt), [accessibility](accessibility-review.md) and [visual review](visual-regression.md).
- [Analysis](performance-benchmarks.md), [resource limits](memory-benchmarks.md), [prior open items](phase4a1-limitations-followup.md), [security](security-report.md), [SBOM](sbom.json).
- [Native failure after test completion](shutdown-failure.txt) · [isolated lifetimes](lifecycle.txt) · [90 scripted UI workflows](controls.json) · [output checks](validation-checks.txt) · [prior cache retries](before-redraw.json) · [preview timings](redraw.jsonl).
