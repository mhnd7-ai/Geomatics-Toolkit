# Phase 3D acceptance evidence · Survey Tools 1.8.0 experimental

[Workflow and installation guide](../../phase3d.md) · [Progress](progress.md) · [Release gates and limitations](release-readiness.md) · [Changes](../../../CHANGELOG.md)

## Downloads

[Installer](../../../dist/survey_tools-1.8.0.zip) · [Windows testing kit](../../../dist/Geomatics-QGIS-Phase3D-Testing-Kit.zip) · [SHA-256](downloads.sha256) · [Arabic PDF](QGIS_Phase3D_Manual_Testing_AR.pdf) · [Arabic instructions](laptop-ar.md) · [Blank CSV](Checklist.csv) · [Printable checklist](Checklist.pdf)

Use Download raw file. Verify the outer ZIP using Get-FileHash in PowerShell with -Algorithm SHA256. Extract All, then install only the inner ZIP. The 15 directories include the portable project, sample outcomes, four v1 workflows, an invalid polygon, duplicate IDs and near points. All physical laptop results remain blank.

## Test matrix

| Scope | Outcome | Evidence |
|---|---|---|
| Merged #39 c702913 | PASSED · 69 standalone, 50 PyQGIS, Tk, exchange, desktop smoke | [Baseline](baseline.txt) |
| Debian Python 3.12 | PASSED · 74 standalone including AutoCAD package checks | [Unit log](unit.txt) |
| Debian QGIS 3.40.6 with Python 3.13 | PASSED · 60 host tests, including original tool dispatch, new profiles, verification gates and cancellation | [Host log](host.txt) |
| Installed ZIP in Linux Desktop | PASSED · 20 fresh processes, each with 60 cases, relocated labs, reload and exit 0 | [Exit codes](cycles.txt) · [First run](desktop/desktop.txt) · [Images](desktop) |
| Tk / large exchange | PASSED | [Window](window.txt) · [Checks](checks.txt) |
| Generated workbooks | PASSED · 12 independent reader checks | [Log](excel-reader.txt) |
| Linux 3.10, 3.12 and QGIS 3.44.16, Windows Python | See latest PR checks for each revision | [Actions](https://github.com/mhnd7-ai/Geomatics-Toolkit/actions) |
| Actual Windows 3.44.16 Desktop and Microsoft Excel | NOT TESTED · requires physical laptop | [Two plans](laptop-ar.md) |
| Physical disk exhaustion and power loss | NOT TESTED · controlled interruption and storage faults exercised instead | [Recovery timings](resume.txt) |

[Benchmarks](performance.md) · [Coverage](coverage.md) · [Security and dependencies](security.md) · [SBOM](sbom.json) · [Sample maps, PDF and Excel](samples)

## Reproduction and limitations

Use the root [developer commands](../../../AGENTS.md) and tests/desktop_cycles.sh 20 on Linux with Xvfb, Poppler, xauth and unzip. Set QT_SCALE_FACTOR=1.5 for the same display simulation. The harness reinstalls by extracting the ZIP to a disposable profile shared across launches. Each successful process ends by normal window close. A loop reuses test cases. Do not sum runs as separate unique tests. GUI automation includes injected dialog responses. Screenshots use actual widgets in Xvfb. Rendered sample PDF pages were rasterized with Poppler and visually sampled.

The relocated lab uses an Arabic directory, opens the project, checks seven layers and runs the shipped full presets plus preview, safe copy, inspection and expected critical rejection. Input hashes are compared for the full presets. For independent spreadsheet checks use python qa/phase3d/check_excel.py dist/Geomatics-QGIS-Phase3D-Testing-Kit.zip with test-only openpyxl. For extra XY inputs run python generate.py 500000 fresh.csv from 02-Synthetic-Data. The generator requires a new file.

The plugin rebuild is byte-identical to the tracked ZIP. The kit has a verified internal manifest. Generation times and report/project metadata can differ between lab builds. AutoCAD remains independent. No stable release, marketplace submission, schedule, tag or merge is part of this review.
