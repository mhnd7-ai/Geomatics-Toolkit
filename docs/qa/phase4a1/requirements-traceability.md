# Implementation and evidence

Task | Status | Implementation | Verification and boundary of claim
---|---|---|---
1 | PARTIAL | geo_store, geo_resume, geo_catalog, geo_engine | [Recovery](download-recovery.md), [probes](providers.txt). Managed endpoint configuration tested offline. Public Overpass unavailable. Explicit local import instead of automatic local substitution.
2 | PARTIAL | geo_entities.integrate, geo_import.spreadsheet | test_global_inputs in [host](host.txt), Alexandria governorates. Two vectors per step. Official data via files. No arbitrary table join or automatic legal resolution.
3 | PARTIAL | geo_entities.compare and score | [Labels](duplicate-detection.md). Feature review available. No independent ground truth in national data.
4 | PARTIAL | geo_catalog.discover, geo_entities.choose, geo_hierarchy | [HDX and gbOpen](alexandria-regression.md). Country hints and parent codes where present. No complete historic gazetteer.
5 | PARTIAL | geo_catalog.specialized, geo_grid.remote, geo_hydro | [Product samples](provider-validation.md). Climate and HydroSHEDS core local only.
6 | PARTIAL | geo_grid | [Reference cells](raster-validation.md). One zone per operation. No fractional count redistribution.
7 | PARTIAL | geo_budget.snapshot | [Reuse and costs](performance-comparison.md). Exact regional selection reuse. Cold PBF decode remains expensive.
8 | PARTIAL | geo_budget, geo_import, geo_osm | [Address-space tests](memory-benchmarks.md). Native libraries and result layers outside hard memory control.
9 | PARTIAL | geo_resume.Partial, geo_store.Cache | [Interruption and recovery](download-recovery.md). Automated protocol verification. Live server restart behavior unverified.
10 | PARTIAL | geo_reference, geo_catalog.recommend, geo_spatial | [Ellipsoid and axes](crs-validation.md). Horizontal only, optional grid installation outside the plugin.
11 | PARTIAL | geo_credits, atlas, reports | [PDF](credits.pdf), [manifest](credits.json). Companion credits with recognized inputs, no legal certification or universal print embedding.
12 | COMPLETE | qa/phase4a1/world.py | [Twelve regional samples](international-validation.md). Scope is the regional exercise with geographic features. No national coverage claim.
