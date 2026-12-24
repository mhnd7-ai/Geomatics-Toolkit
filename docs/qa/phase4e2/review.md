# Phase 4B.2-E2 · Countries and cached search

Load the catalog, then use **Coverage and ID changes** for one selected territory or all listed territories. The profile tracks up to 2,000 recent level ID changes between observed snapshots. An unavailable provider does not count as a deletion. Duplicate geoBoundaries levels and shared boundary IDs are excluded from the selector. Shared names are warnings, not proof that two territories are equivalent. Cached file presence and catalog counts do not certify field accuracy, currency or network health.

Enter a name or code in the region filter, choose **Search cache** and select a result. Exact normalized names rank above prefixes and substrings. Results include provider, territory, level and source ID. Refine searches exceeding 100 matches. This operation always uses cached data. **Search loaded levels** retains the session search including approximate matches.

The first query builds a SQLite name index inside the cache. Subsequent queries verify source hashes, rebuild changed slots and prune missing or corrupt files. Reopening a result requires a unique matching ID, source fingerprint and name. No geometry is stored in the index. **Clear search index** removes that database and clears the session list while retaining source files and country history. Names of evicted files may remain on disk until the next search or index clear. Rechecking large files has an I/O cost.

Coverage includes Natural Earth ADM0 and ADM1, supported HDX administrative levels and cached geoBoundaries files referenced by the current cached catalog. Private local imports and drawn shapes remain session-only. Search depends on supplied names and aliases and does not translate arbitrary place names.

[Offline fixtures](../../../qa/phase4e2/verify.py) cover identifier changes and collisions, multilingual aliases, two levels, reuse, replacement, corruption, removal and rebuild. [Natural Earth probe](../../../qa/phase4e2/live.py) downloads real files before disabling network transfers, searches six territories and exercises Qt selection with a scripted choice. Run only in an isolated profile.
