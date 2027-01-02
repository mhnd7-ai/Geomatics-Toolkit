# Changelog

## 1.10.1 experimental candidate — unpublished

- Hospital E1: Autonomous hospital refresh, dashboard and audit improvements.
  - Fix rediscover() to use current accepted data (Hospital D verified editions) instead of Hospital C baseline.
  - Unify timing calculations and data age using UTC (datetime.now(timezone.utc)) across hospital_engine and hospital_dashboard.
  - Support indexed reference arrays with protection of Hospital C and D fingerprints (SHA-256 checksums preserved).
  - Move hardcoded classifications and exceptions to configurable, updatable, verifiable JSON files (classifications.json, national_records.json).
  - Fix BOM issue in audit.csv (removed UTF-8 BOM, readers use utf-8-sig for backward compatibility).
  - Add regression tests for 2027 year transition, especially Zambia OFFICIAL_DERIVED validation.
  - Ensure no regression in 100 accepted countries coverage or loss of source evidence.
  - Tested on Python 3.10 and 3.12, compatible with QGIS 3.40.6 and 3.44.16.
  - Rebuilt plugin package (survey_tools-1.10.1.zip) verified reproducible.

- Detach private canvas resources, invalidate cancelled jobs and guard shutdown. The historical native fault remains under investigation.
- Compare boundary editions, filter spatial parents, search loaded levels, pin cache entries and stream grouped atlas exports.

## 1.10.0 experimental candidate — unpublished

- Add the bilingual Global Atlas Generator through Home, the toolbar and the plugin menu.
- Discover administrative records, select geographic areas and export reviewed layers with metadata and optional point atlases. Preserve workflow v1 and the prior Processing algorithms.
- Extend international OSM filters and retain WGS84 on mixed collection output. Existing geospatial jobs need fresh receipts after this engine change.
- [Global validation and restrictions](docs/qa/phase4b/README.md). No release or AutoCAD change.

## 1.9.1 experimental candidate — unpublished

- Add auditable two-source integration, entity and hierarchy review, local OSM and Natural Earth places.
- Validate grid cells, mosaic and clip aligned tiles, and protect population totals.
- Add persistent transfer checkpoints, resource profiles, regional selection reuse and source credits.
- See [measured results and remaining limits](docs/qa/phase4a1/README.md). AutoCAD unchanged.

## 1.9.0 experimental candidate — unpublished

- Add nine Global atlas data algorithms to the existing provider and reusable workflow operations.
- Discover gbOpen levels, retrieve boundaries, import vector/raster sources, retain OSM geometry families and optionally derive sites.
- Stage GeoPackages, audit source quality and provenance, support offline replay and indexed spatial assignment.
- See [evidence and limitations](docs/qa/phase4a/README.md). No AutoCAD changes.

## 1.8.1 experimental candidate — unpublished

- Added selective review, diagnostic XYZ quarantine, unit-aware point proximity and topology checks. Fixed repeated issue counting and stale UI selection.
- Added local session restoration, checkpoint locking, structured projects, map inserts, draft disconnection and legacy export.
- Fixed Excel metadata overflow for large review sets and optimized strict XY import.
- [Compatibility, limitations and acceptance](docs/qa/v1.8.1/README.md). No change to AutoCAD versioning.

## 1.8.0 experimental candidate — unpublished

- Configure four projects from Automation → Run Full Workflow or reuse standard JSON.
- Review issues before editing a copy. Preserve padded survey numbers and reject ambiguous spellings in new project comparisons.
- Pause between steps, retry from verified checkpoints and arrange nodes manually.
- Generate inline-string XLSX, optional vector map pages and project summaries.
- [Windows kit and actual test evidence](docs/qa/phase3d/README.md). Keep experimental status pending acceptance. No AutoCAD version change.

## 1.7.1 experimental candidate — unpublished

- Protect workflow-report.json during planning and reject invalid geographic longitude.
- Reset progress on rejected runs, handle task destruction and keep controls accessible on small screens.
- Request geometry without unused attributes during validation. [Timings vary by workload](docs/qa/phase3c/performance.md).
- [Windows testing lab and verification evidence](docs/qa/phase3c/README.md). Pending manual acceptance. No AutoCAD version change.

## 1.7.0 experimental candidate — unpublished

- Edit v1 workflows visually or in JSON. Use five starter workflows, Home and optional local history.
- Generate service atlases and nine report types with [bilingual instructions](docs/phase3b.md).
- Improve cancellation and progress handling, output protection and memory use on sorted comparisons.
- [Test evidence, limitations and release gates](docs/qa/phase3b/README.md). AutoCAD remains independent.

## 1.6.0 candidate — Phase 3A merged

- Run saved JSON workflows in QGIS Processing and a bilingual background task editor.
- Process selected files or one folder with per-step results and no replacement of existing outputs.
- Share comparison, CSV writing, survey validation and point import across command-line and host tools. Stream input records and free consumed observations.
- See [installation and limits](docs/batch.md) and [test evidence](docs/qa/phase3/README.md). The AutoCAD review bundle remains RC3.

## 1.5.0

Added neighborhood service analysis in Processing, review flags and GeoPackage output. [Release notes](https://github.com/mhnd7-ai/Geomatics-Toolkit/releases/tag/v1.5.0).
