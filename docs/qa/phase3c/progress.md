# Phase 3C execution log

Scope reconstructed from the current request and open release gates. The earlier numbered 3C brief was not available. This is the working checklist, subject to reconciliation with that brief.

1. Verified #38 merged into c7a109e. Same tree as 1732ebc. Eight clean local worktrees, no 3C branch, stash or matching GitHub issue/PR. Created feat/phase3c-final-stabilization.
2. Baseline on the merge tree passed 65 standalone and 43 PyQGIS tests. Both main Actions runs successful.
3. Reproduced and fixed two acceptance failures. Reserve workflow-report.json in preflight and check longitude ±180 for geographic XY. Keep projected metres unchanged. Request only geometry for duplicate inspection.
4. Experimental 1.7.1 preserves the merged 1.7.0 artifact. QGIS 3.40.6 normal close after unload, reload and 44 cases returned exit 0 in Xvfb.
