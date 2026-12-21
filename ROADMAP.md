# Geomatics Automation Engine


See the [Phase 4A.1 stabilization evidence](docs/qa/phase4a1/README.md) before binding the 4B selector to the data engine.
[QGIS 1.8.1 stabilization](docs/qa/v1.8.1/README.md) is experimental. Windows acceptance and maintainer approval remain open. That baseline predates the [global atlas roadmap](docs/phase4/roadmap.md).

دُمج محرك المقارنة في [طلب الدمج 35](https://github.com/mhnd7-ai/Geomatics-Toolkit/pull/35). اتنشر تحليل خدمات الأحياء في 1.5.0. التكامل مع المحرك وتشغيل الدفعات قيد المراجعة.

This plan covers workflow automation. See the [community roadmap](docs/community-roadmap.md) for broader project priorities and [AGENTS.md](AGENTS.md) for development and test instructions.

## 1. GitHub automation — merged

[PR #25](https://github.com/mhnd7-ai/Geomatics-Toolkit/pull/25) added scheduled tests, coverage, dependency updates, security reports, a runtime SBOM and release staging with checksums. A matching tag triggers checks before draft creation. See the [release procedure](docs/github-automation.md). Store submissions and final publication remain manual.

## 2. Python workflow engine — merged

[Run the sample workflow | تشغيل المثال](docs/workflow.md)

**First PR.** Build one end-to-end workflow using the existing repeat-survey example. Keep it runnable with ordinary Python 3.10 and 3.12. Defer host UI, background scheduling and drawing changes to later milestones.

1. Define a versioned JSON document with ordered steps, unique IDs, registered operation names, typed parameters and explicit references to earlier outputs. Keep the registry independent of QGIS and AutoCAD. Reject unknown operations, duplicate IDs, unsupported versions, missing inputs and forward references before execution. Treat JSON as data and never evaluate supplied code.
2. Implement a sequential runner with a cancellation check between steps. Record step ID, status, duration, counts and safe error messages. Mark dependent work skipped after failure. Preserve input files and remove incomplete output.
3. Use `survey_tools/repeat_survey.py` for comparison and `compare_surveys.py` as the CSV compatibility reference. Match point numbers on a common metre grid with explicit horizontal and vertical tolerances. Retain the existing inclusive thresholds and four statuses.
4. Save and reload a sample workflow plus a short bilingual walkthrough. Use root-level `test_*.py` files so ordinary unittest discovery runs the new tests.

### Acceptance checks for the first PR

[PR #35](https://github.com/mhnd7-ai/Geomatics-Toolkit/pull/35) · [Post-merge tests](https://github.com/mhnd7-ai/Geomatics-Toolkit/actions/runs/50567714458) · [Security](https://github.com/mhnd7-ai/Geomatics-Toolkit/actions/runs/50567714425)

- [x] A clean Python environment can run the sample without QGIS, Qt or AutoCAD.
- [x] Saving and reloading preserves step order, parameters and output references.
- [x] A synthetic fixture exercises `within`, `review`, `new` and `missing`. Compare the report against the existing calculation, including equality at the tolerance boundary.
- [x] Invalid configuration creates no output. A failed or cancelled run leaves no partial report and preserves pre-existing files.
- [x] Tests exercise cancellation, a failing step and skipped dependents. Report the commands and CI results in the PR.

## 3. QGIS integration — Phase 3D experimental review

- Released in [#36](https://github.com/mhnd7-ai/Geomatics-Toolkit/pull/36): neighborhood analysis, boundary flags and GeoPackage output.
- Phase 3A merged via #37, candidate 1.6.0: shared registry, [bilingual JSON editor, batch workflows and background tasks](docs/batch.md). See [QA](docs/qa/phase3/README.md).
- [Phase 3B experimental 1.7.0](docs/phase3b.md) adds a visual editor, atlas, nine report types, Home, memory and reliability improvements. [QA results](docs/qa/phase3b/README.md).
- [Phase 3C stability and desktop verification](docs/qa/phase3c/README.md) targets experimental 1.7.1. Windows laptop validation, review of performance variability and maintainer approval remain open.
- [Phase 3D](docs/phase3d.md) introduces quality policies, checkpoint recovery, execution monitoring, workbook and map output, visual layouts and four project workflows. [Acceptance gates](docs/qa/phase3d/release-readiness.md) remain open. AutoCAD automation and scheduling are deferred.
- Open items include physical laptop acceptance, custom layout and styling verification, sustained memory testing and manual release review.

Original acceptance goals follow.

- Feed `count_services` into `indicators` in `survey_tools/community.py`. Run against `examples/neighborhood_services.gpkg` and persist the resulting layer to a new GeoPackage.
- Compare each neighborhood with the two manual operations. Preserve neighborhoods without services and the existing NULL behavior for missing or zero population. Flag ambiguous boundary points for review.
- Add folder processing, per-file results, progress and cancellation. Test repeated filenames, Arabic paths, invalid CRS and preservation of originals.
- Add Atlas export explicitly. The existing [layout exporter](qgis/export_layouts.py) skips Atlas layouts. Verify page count, feature filtering and readable PDFs in the installed plugin.

## 4. Global atlas — 4A experimental

[Engine and scope](docs/phase4/architecture.md) · [4A–4G](docs/phase4/roadmap.md) · [Deferred final acceptance](docs/qa/phase4/FINAL_LAPTOP_ACCEPTANCE.md)

## Independent AutoCAD integration — proposed

Separate selection prompts from reusable calculations in AutoLISP. Pilot a parcel workflow that measures selected boundaries and exports a report. Add multi-drawing processing after verifying cancellation and undo on disposable copies.

- Validate the two demo rectangles against 7,200 square drawing units and 460 units of perimeter. Record skipped or invalid geometry.
- Test the actual bundle in AutoCAD 2027 on Windows, including ribbon, F1 and restart. Retain static packaging tests and document manual evidence separately.

## 5. Scheduling and interoperability — proposed

Add local scheduling, monitored folders and a documented QGIS–CAD exchange format. Include CRS, units, axis order, point IDs and elevation metadata. Demonstrate a round trip with synthetic data, duplicate-event handling and recovery after an interrupted export.

## Maintaining this plan

Link merged PRs and test evidence when completing a milestone. Choose version numbers and release dates when scope is confirmed. The phases above describe proposed work beyond phase 1.
