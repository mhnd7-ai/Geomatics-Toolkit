# Experimental 1.8.0 review gates

- [x] Local automated baseline, supported v1 regression tests, isolated Linux Desktop, candidate ZIP and portable lab.
- [ ] Check current GitHub head and all applicable jobs in the PR.
- [ ] Physical Windows 3.44.16 profile, actual Excel, UI scaling, keyboard, pause and recovery on the laptop.
- [ ] Review residual limitations and performance before promotion.
- [ ] Explicit maintainer acceptance. No tag or publication authorized.

## Known limits

1. Cleaning supports normalized fields on schema-preserving copies. Preview is a report, not a per-row editing grid. No automatic merge, imputation or arbitrary schema casting. A 2D repair changing geometry type is refused. Original XYZ parsing rejects malformed input, including duplicate numeric IDs, before layer rules can run. Use the supplied issue GeoPackages for those tests.
2. Validation uses explicit declared tolerances and common vertical reference. It cannot certify a datum declaration. Geographic distances for proximity are angular. Polygon overlay may expose floating-point slivers. Invalid layers without a CRS can be rejected at import before marker generation. Use QGIS selection and zoom for markers. Exact line and polygon matches are representation-sensitive.
3. Monitoring covers editor/wizard jobs. Standalone Processing uses its own native feedback. History keeps bounded status summaries and the latest exportable detail. No reliable ETA or per-worker CPU attribution. Pausing is cooperative between steps. Time inside a native call, input hashing or output verification can delay cancellation.
4. Recovery is explicit and local. Retry verifies completed exports and may recompute memory dependencies. No automatic crash discovery. Old attempts persist as separate reports. If an export exists without a receipt, start in a fresh directory. No actual power loss test. A terminal validation failure with existing unverified output can require a new run.
5. Reports include a streaming workbook with Summary and Results, not arbitrary sheet design. Worksheet style and formula safety were checked programmatically. Physical Excel remains unverified. Report output sizes can be limited by Excel cell limits.
6. PDF maps use native vector page primitives with separate map pages. Label placement is bounded. Dense overlap, arbitrary user symbology, complex scripts and print quality need manual review. Map overlays use the supplied layers. Use the atlas for per-district filtering. An overview repeats the source extent. A zero horizontal difference yields no segment.
7. Layout controls use optional v1 metadata. Earlier strict readers need the visual field removed. Group labels support coordinated movement. Copy/paste is internal. Reconnection replaces a required link. There is no standalone disconnect that leaves an invalid node. Large graph routing and screen readers need further review.
8. Project types determine operations and units. Edit generated v1 steps to customize optional formats or policies beyond the wizard. The output uses numbered names and nested per-report folders instead of an enforced ten-directory tree. Full project summaries aggregate issue occurrences and can count the same finding again at revalidation. The small examples do not establish scalability of every preset.

AutoCAD packaging regression tests ran. AutoCAD, Civil 3D, ArcGIS Pro and PIX4D desktop use are outside this QGIS phase. No scheduling or CAD automation work was started.
