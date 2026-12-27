# 4C.3-A classification verification

[API and mathematical conventions](../../phase4/classification.md) · [tests](../../../test_classification.py) · [local transcript excerpt](results.txt) · [measurements](bench.csv)

Based on PR 45 at 3b078a6. Debian 13 amd64, Python 3.12.14 standalone and QGIS 3.40.6 with system Python. Original 111 standalone tests passed. With the classifier 123 passed, including 12 new cases. 96 PyQGIS regressions passed separately. No failures or skips in those suites. New module statement coverage 209/210 (defensive pretty-grid failure not reached). Scoped Ruff and Bandit medium severity/confidence checks passed. No runtime dependency added.

Independent exact Jenks oracle enumerated every allowed split combination in 209 small dataset/class-count cases, minimizing sums of within-group pairwise squared distances divided by group size. All objectives agreed. Fixtures include repeated and offset integers. The 512/513 threshold and a concentrated distribution with a distant maximum test bounded behavior. The approximation has no guarantee of global optimality. A separate membership oracle checks each interval for each observation, including reordering and all counts from two to twelve. Independent decimal pair differences check population SD on extreme data. The same ZIP passed local 4C.1, 4C.2 and [4C.3-A](../../../qa/phase4c3a/host.py) host probes. The last probe reads a nullable QGIS memory field and verifies all six methods.

## Reproduce from the repository root

Use an isolated environment with the project requirements for standalone runs. Use the [thematic matrix](../../../.github/workflows/thematic.yml) for 3.40.6 and 3.44.16 package probes. See [PR checks](https://github.com/mhnd7-ai/Geomatics-Toolkit/pull/45/checks) for remote execution status.

```sh
python -m unittest discover -v
python -m coverage run --source=survey_tools.classification -m unittest test_classification
python -m coverage report -m
QT_QPA_PLATFORM=offscreen /usr/bin/python3 tests/qgis_workflows.py
PYTHONPATH=. python qa/phase4c3a/benchmark.py
```

## Performance

AMD EPYC 9V74, four-CPU quota, shared Linux host. [Script](../../../qa/phase4c3a/benchmark.py) runs three fresh processes per method and size (90 total), five classes, deterministic permutation of consecutive integers. Timings include input iteration and sorting. Peak RSS is the largest process high-water mark of the three runs, including interpreter overhead. Each run checks counts against the integer domain and verifies mean and median. Every benchmark Jenks fit exceeds 512 distinct values and uses approximation. These results exclude GIS provider I/O and rendering.

## Package

Experimental version 1.10.1 retained. The Python 3.12 and system Python builds compared byte-for-byte. ZIP integrity passed. All previous entries were unchanged when decompressed, with only survey_tools/classification.py added. SHA-256 for this PR snapshot is 5c1bf32337c71dfa1a94a58af2e81771094dd53bb4454e65477a85d3a7e84de0.
