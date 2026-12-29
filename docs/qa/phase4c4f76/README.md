# F7.6 independent remediation

> Historical results for the indicated revision. See [F7.7](../phase4c4f77/README.md) for the later package, audit and native exit protocol.

Compared with 46ab510611fb2e53610c946bd7ef4c88c5f6fbb1 on PR 47. The reconstructed audit is a lead, not a test log. Its 19 listed counts sum to 115. Local Python 3.12.14 discovery on the baseline found 103 across those modules and 142 overall. Differences (reported → observed) were resilience 7→6, classification 14→13, globe_rules 8→5, workflow 12→10, batch 13→9 and autocad_marketplace 5→4. The claimed 109 cannot be reconciled without original logs.

|ID|Independent finding and response|Evidence or limit|
|---|---|---|
|M1|Confirmed numeric coupling. Home persists action IDs and migrates old positions. Plugin resolves handlers by ID.|qgis_workflows stable actions, reorder, removal and missing icon|
|M2|Confirmed contact distributed. Current ZIP uses GitHub owner noreply and tracker. Prior published history unchanged.|A monitored publisher mailbox still needs approval before public distribution.|
|M3|Intentional. Retained Experimental 1.10.1.|metadata.txt and package tests|
|M4|Confirmed floating standalone installs. Hash-locked runtime in Windows and Linux CI. Security audit uses same lock.|QGIS supplies its own libraries. CI tooling remains range-based.|
|M5|Confirmed single-page assumption. Validate totals, IDs and study years, derive official detail links. Official detail 151 is a fallback on the same host.|test_remediation76, [live receipts](catalogues.txt). No independent redundant CAPMAS server established.|
|M6|Confirmed scope failure on malformed catalogues. Preserve selected verified vintage, unknown freshness and last good snapshot. Rotate scheduled checks.|Discovery isolation and throttled archive tests. No valid edition still fails that scope.|
|M7|Confirmed unlimited stale age. Explicit bounded grace, incompatible version rejection, stale credits and provenance. Legacy unversioned indexed offline bytes require matching digest.|Fault tests at 31 and 33 days, offline index regression. No claim that third-party exports preserve warnings.|
|L1|Mixed-number corruption not reproduced. Numeric and text modes are separate. Reject blank headers.|Leading zero tests in test_remediation76|
|L2|Confirmed weak diagnostics. Check counts and provider response, fail unpublished imports with batch location.|PyQGIS short writes. Some providers identify only the affected range.|
|L3|Duplicate acceptance rejected. Ordered input requires increasing numbers. Descending input restarts with an index or fails.|Adjacent and nonadjacent cases|
|L4|Partial finding. Successful PDF directory is output. Clean failed empty directories and temporary scratch files.|PDF exception and cancellation tests|
|L5|Confirmed blocking lock path. Main thread fails fast. Worker waits remain bounded and cancellable.|[Measurements](timing.txt) cover contention, not all GUI I/O.|
|L6|Confirmed static availability. Query ISO-specific public WPGP file listings and validate canonical product paths. Keep legacy 2000–2020 product limits.|Six countries, offline replay. Other WorldPop products have different semantics.|
|L7|Defensive fix. Use packaged icon on null theme result.|Injected null, no assertion of missing stock icon|
|L8|Rejected. QGIS supports hasProcessingProvider. Use canonical True.|[QGIS metadata specification](https://github.com/qgis/QGIS-Documentation/blob/master/docs/pyqgis_developer_cookbook/plugins/plugins.rst)|
|L9|Tracked files survive ignore rules. Explicit current ZIP exception, staged CRC validation and replacement.|Write failure preserves prior package. Old tracked packages untouched.|

## Reproduction

Run from repository root with locked runtime dependencies. Linux standalone discovery passed 152 tests. QGIS 3.40.6 passed 98 PyQGIS tests and offline packaged host. Run the Desktop script using the clean profile environment in tests.yml. See PR checks for final container results.

```sh
python -m pip install --require-hashes -r requirements-runtime.lock
python -m unittest discover -v
PYTHONPATH=. python qa/phase4c4/timing76.py
PYTHONPATH=. python qa/phase4c4/discovery76.py  # opt-in live probes
python scripts/build_plugin.py /tmp/package76
cmp dist/survey_tools-1.10.1.zip /tmp/package76/survey_tools-1.10.1.zip
unzip -q /tmp/package76/survey_tools-1.10.1.zip -d /tmp/package76
export QT_QPA_PLATFORM=offscreen PYTHONPATH="/tmp/package76:$PWD/qa/phase4c2:/usr/share/qgis/python/plugins"
/usr/bin/python3 tests/qgis_workflows.py
/usr/bin/python3 qa/phase4c4/host.py
```

Local Bandit -ll -ii (plugin, scripts and layout_pdfs), pip check, hash-locked pip-audit with CycloneDX output and Ruff E9/F on changed Python passed. These checks do not certify datasets or dependencies.

Discovery receipts verify EGY 2017, USA 2020, BRA and IRL 2022 catalogue matches and WPGP listings across six continents. They do not verify national coverage. The Mexican INEGI 2020 control covers 16 municipalities (9,209,944). In official55.py, after-overlay MAPE reference checks use 16 for GPW (4.81450%) and GHSL (14.07407%), only four for WorldPop (6.24429%). Compare like-for-like on the common codes only. Run the thematic workflow for actual live overlay checks.

## Live edition and recovery controls

After extracting the package as above, run `HOME=$(mktemp -d) /usr/bin/python3 qa/phase4c4/editions76.py` with the same PYTHONPATH. [Raw observations](editions.txt) include snapshot revalidation against the approved edition or CSO contract, codes and numerical totals. Egypt's 27 rows are a bundled transcription with a separately verified CAPMAS publication. Brazil has 27 units, Ireland 26, USA 52 including DC and Puerto Rico (the sum includes Puerto Rico), and Mexico City 16 municipalities only. These checks concern tabular scopes. Geometry joins are separate thematic acceptance checks in selection6.py. Simulated catalogue loss preserved Brazil's fixed edition with unknown freshness. A simulated CAPMAS search failure reached the actual detail endpoint and returned no latest-year claim.

The original launcher timed out before plugin execution with SIP unavailable on the Python path. With the system Python path and Xvfb, QGIS Desktop 3.40.6 loaded the extracted ZIP, ran the dialog suite, reloaded and unloaded. Initial strict cache-version checks also rejected legacy unversioned offline data. The corrected code accepts such versioned lookups only with an exact digest from the index. Numeric field tool calls retain an explicit legacy adapter while new actions and their hints use stable string keys throughout.
