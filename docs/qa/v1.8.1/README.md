# QGIS Survey Tools 1.8.1 Experimental

[Plugin](../../../dist/survey_tools-1.8.1.zip) · [Single Windows acceptance kit](../../../dist/Geomatics-QGIS-v1.8.1-Final-Testing-Kit.zip) · [Arabic guide](FINAL_MANUAL_TESTING_AR.pdf) · [Blank checklist](FINAL_ACCEPTANCE_CHECKLIST.xlsx) · [Digests](downloads.sha256) · [Runtime commit](candidate.txt)

## Evidence by environment

| Check | Outcome | Evidence |
|---|---|---|
| Merged main 31b303a | PASSED 74 standalone, 60 host and one Desktop cycle | [Baseline](baseline.txt) |
| Linux Python 3.12.14 | PASSED 79 standalone, one Tk test and large exchanges | [Unit](unit.txt), [checks](checks.txt), [Tk](window.txt) |
| Linux PyQGIS 3.40.6 Python 3.13 | PASSED 71 integration tests including original tools, builder and four projects | [Host](host.txt) |
| Linux QGIS Desktop 3.40.6 Xvfb | PASSED 20 independent processes, each 71 tests and clean exit. One isolated profile reused across reinstallation cycles. Additional fresh profile after packaging verified relocated 1.8.1 kit | [Exit codes](cycles.txt), [installed probes](desktop/relocation.txt), [screenshots](desktop) |
| Projects and reports | PASSED synthetic presets, 9 historical report types, 5 templates and relocation. FAILED first large D, fixed and rerun | [Stress](projects.txt), [performance](performance.md), [restart](restart.txt), [page thumbnails](raster.jpg) |
| Python 3.10, hosted Windows and QGIS 3.44.16 Linux | External PR checks, see GitHub for current head | Hosted Windows command-line checks cannot attest QGIS on a laptop |
| AutoCAD | PASSED package regression only | Actual AutoCAD NOT TESTED. Independent RC3 unchanged |
| Physical Windows, Excel, assistive technology, real power loss | NOT TESTED | [Acceptance](final-acceptance-ar.md), [promotion gates](release-readiness.md) |

No local suite skips. Storage errors use controlled fault injection, not physical disk exhaustion. A separate worker deliberately exits with 73, then a new process resumes and exits zero. A real power cut is outside scope. Desktop installation here means extracting the candidate into the profile, loading via QGIS and unloading/reloading, not clicking the Windows installer.

## Reference observations

- A transforms 101 from EPSG:32635 to approximately 29.907222957 E, 31.205325519 N. Z for 103 stays −0.25 m. No vertical datum conversion.
- B includes four atlas pages, service counts 2, 0, 1, 1 and a single missing-population warning. A district of 10,000 with two schools has two services per 10,000. Missing and zero population yield no rate.
- C reports 1200.9606 m² and 140.0560 m ellipsoidal, five ring entries including closure. Grid area is 1200 m².
- D checks 0.03 m horizontal and 0.02 m vertical. 101 within, 102 review (+0.04 m), 103 missing, 104 new.
- Cleaning example has five findings, one safe whitespace change and three retained records. Diagnostic fixture isolates two rows. No zero substitution.

[Limitations and mitigations](limitations.md) · [Security](security.md) · [Dependency decisions](dependencies.md) · [Coverage](coverage.md) · [Progress](progress.md) · [Workbook checks](workbooks.txt) · [SBOM](sbom.json). Rendered 52 sample pages via Poppler. Thumbnail review verifies gross layout, not print fidelity or every glyph. Use the full PDFs for acceptance.
