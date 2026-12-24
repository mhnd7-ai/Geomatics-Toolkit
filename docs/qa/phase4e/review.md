# Phase 4B.2-E review of PR 44

The review uses the [original task matrix](../phase4b/requirements-traceability.md) and [4B.1 acceptance follow-ups](../phase4b1/requirements-traceability.md). Each row below remains partial against its full scope. The count measures fully accepted requirements, not percentage of code delivered. E is a verification pass. It changes no runtime code.

| Task | Verified capability and code inspected | Remaining acceptance check |
|---|---|---|
| 1. Interface | globe_ui and globe_window expose Arabic and English navigation and controls. | Check assistive technology and focus across mixed-DPI displays. |
| 2. Countries | globe_data.contacts and country_list use provider identifiers and aliases. | Track renamed and conflicting IDs across releases and validate per-country coverage. |
| 3. Boundary comparison | globe_panels.compare reports overlap, codes and editions. | Add absolute area differences, tolerance controls and evidence for renamed units before automatic matching. |
| 4. Hierarchy | globe_data.rows and load_regions can propose spatial parents. | Preserve reviewed parent corrections across sessions and test disputed and date-line cases. Require authoritative codes for official reporting. |
| 5. Multiple areas | globe_rules.partitions and execute_groups support per-region output. | Verify country and level exports end to end with output hashes and custom folder organization. |
| 6. Preview | globe_map recenters Pacific and polar views. | Test continuous world wrapping with distant territories. |
| 7. Selection | Dialog.pick accepts custom polygons. | Densify projected edges and verify seam crossings before using those drawings for precise clipping. |
| 8. Search | globe.rank and globe_panels.search cover loaded names and aliases. | Persist and invalidate a multilingual index across cached levels. |
| 9. Providers | geo_store.transfer retries eligible public queries. geo_engine.osm honors an explicitly chosen regional alternative. | Verify ordered multi-provider recovery and distinguish source health from local failures. An ID must be supplied for Geofabrik. |
| 10. Filters | globe_rules.predicate supports nested conditions. | Discover typed fields across providers and validate remote filtering support. |
| 11. CRS | Dialog.execute rejects vertical targets and supports horizontal operations. | Validate vertical operations and grids before converting elevations. |
| 12. Offline | Cache.fetch verifies content and pin protects a collection. | Support multiple memberships and portable offline collections. |
| 13. Performance | globe_prepare.clip streams features. geo_budget.snapshot caches derived PBF layers. | Benchmark first import and large unions repeatedly with comparable workloads and peak memory. |
| 14. Sessions | snapshot and reopen use region keys and saved preferences. | Restore drawn geometry and local inputs and repair missing references. |
| 15. Recovery | failed_groups retries grouped work. C1 verified normal shutdown under stress. | Interrupt a running process and verify stage-level resumption with independent dependency checks. |

## Decision

Keep the PR open under the original full-completion requirement. Start with tasks 3 and 4 because incorrect region matches change service counts and map labels. Restrict exploratory 4C work to verified input polygons, explicit parent codes and horizontal CRS. Defer formal handoff. Desktop stress results reduce uncertainty about shutdown but cannot prove the original crash impossible.

[Desktop stability](https://github.com/mhnd7-ai/Geomatics-Toolkit/actions/runs/51538785473) and [regional extracts](https://github.com/mhnd7-ai/Geomatics-Toolkit/actions/runs/51540391686) apply to the same 1.10.1 ZIP. Owner laptop acceptance remains deferred through 4G.

## GUI evidence

The [packaged test](../../../qa/phase4e/gui.py) ran inside QGIS 3.44.16 through PyQGIS and Qt offscreen. It selected three service categories, set custom rectangular study areas, clicked Start, reopened clipped GeoPackages and compared sorted OSM IDs on offline replay. This verifies the controls and worker path. It does not exercise mouse drawing, manual Desktop launch, country search or full administrative boundaries.

[First attempt](https://github.com/mhnd7-ai/Geomatics-Toolkit/actions/runs/51541540009/job/159291414452) recovered from a Sydney 502 but the Monaco connection failed. [Rerun without code changes](https://github.com/mhnd7-ai/Geomatics-Toolkit/actions/runs/51541540009/job/159293239393) succeeded. Cairo recovered after a timeout. A complete outage still requires an explicit alternative or previously cached data.

| Area | UI | Source | Online | Offline |
|---|---|---|---:|---:|
| Cairo | Arabic | Overpass | 35 | 35 |
| Tokyo | English | Overpass | 120 | 120 |
| Sydney | English | Overpass | 63 | 63 |
| Monaco | Arabic | Geofabrik fallback | 34 | 34 |

Counts refer to clipped representative points in those windows from © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright). Phase D counted results before the final GUI clip. Neither count is an official service census.
