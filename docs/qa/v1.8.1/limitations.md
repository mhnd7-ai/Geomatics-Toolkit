# Phase 3 audit · initial findings on 31b303a

Reproduce with disposable copies from the Phase 3D kit. Rows combine related cases with a common cause and fix. Evidence paths refer to this directory and the corresponding regression suites. Residual risks and acceptance decisions follow below.

| ID | Classification / severity | Component, reproduction and cause | Proposed control and regression |
|---|---|---|---|
| Q01 | Confirmed defect / High | Recheck an uncorrected duplicate in full A. presets.summary sums stage counters. Failed gates lose counts. | Aggregate identities, preserve blocked findings and separate detected, unresolved and fixed totals. |
| Q02 | Missing functionality / Medium | Run preview on dirty text. No row-level decision UI. | Review table, selection bound to original data, reject stale edits. |
| Q03 | Incomplete implementation / Medium | Load bad XYZ. Strict parser stops at first error. | Optional diagnostic and quarantine operation preserving lines. Keep strict default. |
| Q04 | Confirmed defect / High | Reverse the order of a line or rotate a ring. WKB equality misses equivalent geometry. | Topological equality with candidate index. |
| Q05 | Missing functionality / High | Use near in geographic layers. Old options are angular only. No sliver tolerance. | Explicit metre mode and area tolerance. Test geodesic and unit handling. |
| Q06 | Intentional data protection / High | Missing CRS, Z, unknown datum, unsafe repair or duplicate IDs. | Refuse unsafe inference, conversion or silent merge. Confirm vertical reference. |
| Q07 | Incomplete implementation / Medium | Run unequal batches. Monitor lacks estimates, native progress and late signal isolation. | Boundary feedback, conditional ETA, outcome and stale callback tests. |
| Q08 | Incomplete implementation / Medium | Restart after interruption. No discovery outside manually selected path. | Opt-in recovery management, verification and restart controls. |
| Q09 | Confirmed defect / High | Corrupt a checkpoint or interrupt between output and receipt. Weak state validation and partial success reporting. | Version and structural validation, no unverified reuse, recovery fault tests. |
| Q10 | Incomplete implementation / Medium | Export a long identifier or many columns. Fixed headers and widths, Excel limits. | Typed selectable sheets, limits, independent reader. |
| Q11 | Incomplete implementation / Medium | Render dense map, inspect overview and chart. Same extent, static layout, long values elided. | Filtering, contextual inset, page layout and raster checks. |
| Q12 | Missing functionality / Medium | Try disconnecting a required port or loading visual JSON with older readers. | Draft-only disconnection and strict export. |
| Q13 | Performance limitation / Medium | Move nodes and routes on 100-step graph. Full redraw and manual editing. | Test navigation, shortcuts, save and restore. |
| Q14 | Incomplete implementation / Medium | Wizard presets bundle settings and flat output paths. | Expose options, optional structured output and readable summary. |
| Q15 | Performance limitation / Medium | Compare matched XY processing, cleaning and dense data. In-memory features and repeated Python calls. | Profile, benchmark, retain numeric and file invariants. |
| Q16 | External platform limitation / Medium | Simulate a full disk or concurrent writers. No global guarantees for network storage or power loss. | Single-writer local output, fail closed. |
| Q17 | Manual verification requirement / Medium | Physical Windows display, assistive technology and installed Excel differ from CI. | A single final session, no intermediate installation. |
