# Phase 3C execution log

The ten original requirements were supplied during verification. Earlier baseline and first desktop smoke runs are retained below. Worktree /workspace/c on feat/phase3c-final-stabilization. Never tag, merge or publish.

1. DONE. Verified #38 merged into c7a109e, identical tree to 1732ebc. All eight original worktrees clean, no 3C branch or stash. Main Actions passed. Baseline 65 standalone and 43 PyQGIS. See inventory.txt and audit.md.
2. DONE for reproduced defects. Reserved the log destination, validated longitude, cleared stale success before rejected runs. Added regression tests and an active worker unload test. First normal QGIS desktop close exited 0. Experimental 1.7.1 keeps 1.7.0 immutable.
3. DONE. Three matched rounds per size and three supplementary pre-3B 2M controls. See performance.md. Mixed results. No speedup claimed.
4. DONE. Analytic controls for UTM 35N, negative Z, resection, Bowditch corrections, DEM and independent rectangle counts, rates, extents and density passed.
5. DONE for automated cases. 48 PyQGIS checks including all 19 tools, five saved templates, batch, nine report types, page counts and rendered school-marker checks on four atlas maps.
6. DONE for Qt/Linux scope. Native Night Mapping and light theme captured at 1.5 device ratio. Tested RTL/LTR, Ctrl+F, Tab, Enter and accessible labels. Scroll editor settings to keep cancel reachable at 860×580. Windows display and screen-reader testing pending.
7. DONE. Reviewed #26–33, Python minima and existing checks. Isolated environment 68 tests. Bandit, pip-audit, pip check, Ruff F/E9, SBOM, release rehearsal and ZIP comparison passed.
8. DONE on Linux. 68 standalone and 50 PyQGIS tests before kit additions. Initial cycle 5 failed editor teardown. After cleanup changes, ten worker stress processes and 20 consecutive Desktop install / startup / suite / reload / normal shutdown cycles passed. Check verification.md and cycles.txt.
9. DONE. Built the experimental Windows kit. Corrected absolute layout fallback paths in the generated project and an initial test expectation for batch filename prefixes. After relocation to an Arabic path the seven layers, five templates, batch, nine reports and both atlas routes passed in QGIS Desktop 3.40.6. Windows laptop acceptance remains NOT TESTED.
10. Candidate prepared. Local suite, packaging, security scans and hashes passed. See README.md for verification scope. Monitor current head in PR checks. Pending Windows laptop evidence and maintainer approval. No tag, release or merge.
