# Phase 3B QA and release decision

**Experimental 1.7.0. Ready for review and manual testing. Hold stable distribution.** Base b5de47a (merged #37, candidate 1.6.0). Debian 13 x86-64. The [ledger](progress.md) records step order. See [release notes](../../../CHANGELOG.md), [user and developer guide](../../phase3b.md) and [Windows checklist](laptop-ar.md).

## Findings

| Severity | Finding and disposition |
|---|---|
| High | Unavailable hard links stopped publication. Windows now uses no-replace rename. Other local filesystems can fall back to exclusive creation. Simulated interruption, read-only and disk-full faults are covered. A hard stop may leave temporary files or an incomplete fallback copy. Inspect outputs and do not share a working folder with other writers. |
| High | Standalone PyQGIS sometimes exited 139 after reporting OK. A native trace implicated QgsVectorLayer destruction via QgsOgrProviderUtils::GDALCloseWrapper. Retained test frames held OGR layers for atlas and cancellation tests. Transfer test fixtures to the test project, drain deletes before shutdown and initialize GUI mode. [Ten separate processes](stability.txt) subsequently returned zero, followed by a clean final suite. Keep monitoring exit behavior. |
| Medium | Failed or cancelled tasks could show 100% or an unavailable log. Reserve completion for successful runs and display report guidance only with an outcome. Preflight feedback is more specific. Runtime failures still use sanitized categories. Native cancellation remains cooperative. |
| Medium | Comparison retained both inputs and Python results. Sorted streams and compact replay rows reduce peak usage. Unordered inputs restart with a general index. XY validation uses packed duplicate keys. At two million XY points the median wall time increased. See [measurements](performance.md). |
| Medium | Background project and layout access risks thread violations. Built-in atlas uses task-owned data. Existing layouts are cloned and rendered synchronously on the main thread. Slow templates can block. Built-in overview redraw cost grows quadratically with coverage count. |
| Low | Updated deprecated field types. Port connections spanning a node now route outside it. Numeric display rounds in PDFs. Inspect JSON before using values. English operation keys remain in Arabic mode. |

## Evidence and compatibility

| State | Scope |
|---|---|
| PASSED | Baseline 55 standalone and 35 PyQGIS tests before changes. Final [65 Python 3.12.14](unit.txt), [43 PyQGIS 3.40.6 on system Python 3.13](host.txt), one Tk window test in Xvfb and [large exchanges and package rehearsal](checks.txt). No skips in these final Linux suites. |
| PASSED | Real Linux QGIS 3.40.6 Desktop launched under Xvfb with the compressed candidate extracted to a fresh profile. [First start](desktop/desktop.txt) and [second start after replacing plugin directory](desktop/reinstall.txt) each ran 43 cases including real Processing, worker and file I/O, provider unload, reload and removal. These repeat the host suite. The desktop script exits explicitly after unloading. It does not exercise normal GUI shutdown. |
| PASSED | [Arabic Home](desktop/home-ar.png), [English Home](desktop/home-en.png), [Arabic builder](desktop/builder-ar.png), [English builder](desktop/builder-en.png), [old menu](desktop/survey-dialog.png). Captured from the installed plugin. Original 19 actions checked for presence and direction. Dialog inputs and interface stubs in the automated tests are simulated. |
| PASSED | Five saved v1 templates executed. Atlas A–D counts 2/0/1/1, approximately 1 km² each, null versus zero preserved. Four combined pages checked via pdfinfo. Inspected first rendered [PDF](samples/atlas.pdf) page and [PNG](samples/0001.png). [Extents](samples/pages.csv) use grid units. Custom layout test checks output and unchanged original extent/layers. Nine report paths exercised including 51 segments across three detail pages and summary. [Population](samples/population.pdf) and [traverse](samples/traverse.pdf) sample renders inspected. |
| FAILED then corrected | Stale ZIP regression during development, unused import and intermittent standalone shutdown above. Final packaging and checks passed. |
| SIMULATED | Injected ENOSPC, EROFS, denied publication and unsupported hard links. A dedicated child exited during staged writing. These do not cover power loss or a real full volume. |
| BLOCKED locally | Windows 10/11 and the owner's laptop. QGIS 3.44.16 and Python 3.10 are separate CI targets. See latest PR checks. |
| NOT TESTED | Interactive plugin manager installation, normal desktop exit under sustained usage, custom/data-defined layouts beyond the fixture, network storage, physical high-DPI and all dark themes, real AutoCAD. AutoCAD package regression checked independently. |

## Quality and security

- Coverage.py measured executed modules under the existing CI omit pattern and the PyQGIS suite scoped to survey_tools. [Standalone](coverage.txt) 90% rounded, [host](qgis-coverage.txt) 90% rounded. [Combined](combined.txt) 2,888 / 3,180 statements (90.82%). This is the union of measured lines, not coverage of every script. Core 93→97%, batch 97→97%, editor 84→93%, point loader 78→88%. Builder 87%, atlas 90%, reports 93%, Home 95%, pages 94%.
- [Bandit full results](bandit.json) found two low-severity XML import warnings in the existing AutoCAD packaging helper. Keep its inputs trusted. No medium/high threshold findings. [Strict pip-audit CycloneDX](sbom.json) found no known vulnerabilities in resolved runtime dependencies. pip check reported no conflicts. Ruff F/E9 passed. [Environment](tools.txt) and [bot recommendations](dependencies.md). These checks do not cover all system GDAL/Qt libraries or guarantee security.
- Use the commands in [AGENTS](../../../AGENTS.md), [CI](../../../.github/workflows/tests.yml) and [security](../../../.github/workflows/security.yml). Use separate COVERAGE_FILE locations for standalone and host coverage, then coverage combine and coverage report -m. Extract a fresh plugin copy for every desktop run.

## Release gates

- [x] Rebuilt [ZIP](../../../dist/survey_tools-1.7.0.zip) twice, compared bytes with cmp, tested archive CRC and verified [SHA-256](SHA256SUMS.txt) in isolated staging. No release, tag, submission or AutoCAD changes.
- [x] Synthetic fixtures, failure recovery, bilingual screenshots and matched benchmarks.
- [ ] Check both latest branch and PR Actions, including Windows file exchange and pinned 3.44.16. Record outcomes in PR.
- [ ] Run the [manual checklist](laptop-ar.md), including real installation, custom atlas filtering, large PDF readability, long sessions, scaling, normal exit, cancellation and active task unloading.
- [ ] Review XY slowdown at two million rows, storage fallback, high DPI memory and advanced layout behavior. Improve native cancellation and explicit error categories where possible. History covers the dialog and editor only. Reports use separate atlas maps and CSV for spreadsheets. No embedded report maps or native XLSX.
- [ ] Require maintainer acceptance before changing experimental status, merging or publishing.
