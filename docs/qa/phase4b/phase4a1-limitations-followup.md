# Phase 4A.1 follow-up

1. Overpass returned HTTP 502. Its live endpoint remains externally blocked here. Retry and offline alternatives exercised.
2. Manual substitution and explicit fallback preserve source choice. No invisible endpoint rotation.
3. Missing parent IDs produce spatial candidates. Consent required.
4. Distinct editions remain separate. A provider match is not authoritative.
5. Missing Arabic names fall back to available names without generating translations.
6. Ambiguous search results retain source IDs and require selection.
7. Use existing two-source Processing integration before importing a combined vector. GUI prepares one feature source per run.
8. Matching emits candidates, not deletion or verified identity. No real-world precision estimate.
9. First PBF decode remains CPU intensive. Run in worker with bounded region and reusable cache.
10. Offline requests use validated files. No pinning against eviction.
11. Cancellation is cooperative. Retry uses a new folder. Native calls and socket reads may return late.
12. No vertical transformation guarantee. Missing local resources can still prevent transformations.
13. Raster product permissions, alignment and NoData limits remain. Use compatible authorized local tiles.
14. Attribution is preserved in companion metadata. Redistribution remains subject to source rights.
15. Windows QGIS depends on provisioned desktop binaries. A Windows Python job does not establish Desktop compatibility.

See [earlier limitations](../phase4a1/remaining-limitations.md).
