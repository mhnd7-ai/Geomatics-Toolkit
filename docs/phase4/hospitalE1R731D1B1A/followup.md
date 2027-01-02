# D1-B.1-A · Is the last active task still running at shutdown?

Original failure baseline 1699f58fab54bff6b0ce05896d652fb784ea2468. Prior investigation and unchanged package at 8a3749de2f9d930cbbafd6091e7bb4645a0015f8. Additional diagnostics at da108f9. See PR #49 for evidence HEAD. The [prior handoff](README.md) contains host details, package fingerprints, original defect reproductions and the earlier stock, cancellation and concurrent comparisons.

**UNRESOLVED** for the original native fault. The previous active task observation now has a narrower interpretation. At the probe after project clearance, the type returned by Qt's meta-object system is QgsProxyProgressTask. The Python wrapper type alone showed QgsTask. The same manager lists no active tasks at aboutToQuit in each new run. No task was cancelled or delayed by the observer.

## Additional targeted runs

[Process results](followup.json) cover five additional full Desktop runs. They are separate from the earlier 15 full runs, stock controls and CI smoke tests.

- [D1-B](pointerB.txt) and [corrected ZIP](pointerC.txt) ran concurrently under GDB on 3.40.6 with QA_EXTRACTION=lite. The D1-B run uses its own original qgis_workflows.py (99), the candidate runs 101. On each, the final PROXY_FINALIZE success=1 pointer matches the task visible after clear. Both exited 0. No FINISHED_LOCK hit.
- [3.40.6](follow340.txt) under GDB and [3.44.16](follow344.txt) without debugger ran concurrently with QA_EXTRACTION=worker. Both finished all 101 checks, registered two-page OCR and separate optional model inference. Both workers and both Desktop processes returned 0. The Debian native breakpoints do not apply to Ubuntu.
- [Deletion trace](deletion.txt) repeats the ordinary candidate Desktop workload under GDB with the additional deleting destructor breakpoint. The main thread finalized task 0x5620292ee360 successfully, then entered its deleting destructor after the cleared snapshot and before aboutToQuit. Both storage and manager destruction followed. Exit 0.

Reproduce with the commands in README.md plus `export QA_TRACE_TASKS=1` and the mode above. Leave QA_EXTRACTION unset for the deletion trace. Use only the matching amd64 binary for trace340.gdb. The early traces used the complete-object destructor at 0x116e480. The deletion trace also probes the deleting destructor at 0x116e4c0. Compare addresses within one process only. Instrumentation changes timing. Zero active tasks is not a guarantee that Qt worker thread cleanup has finished.

## Acceptance defect and correction

A controlled fixture with a complete log, a zero launcher status and QGIS's explicit signal 11 line was [incorrectly accepted](verifier-red.txt). No evidence indicates that this combination occurred in the original incident. The Linux verifier now rejects explicit QGIS fatal signals and Python fatal segmentation/abort messages from native.log independently of the reported exit code. The probe refuses optimized execution and verifies the discovered suite count and absence of skips. Windows launcher checks rely on exit code and milestones when native.log is unavailable.

[Verifier regression](verifier-green.txt) also sends a real SIGSEGV to a disposable Python child after it writes complete markers, with core files disabled only in that fixture. The harness captured -11 and rejected the run. This is a fault simulation, not a QGIS crash. [393 Python tests](follow-unit.txt) passed. Rebuilding the unchanged experimental ZIP gave the prior SHA-256 and byte-for-byte equality. No production code or statistical records changed in the follow-up.

For subsequent diagnostics preserve both snapshots and correlate any failing worker stack with the manager and storage lifetimes. Do not infer causation from the transient active task count, change global pool settings or drain unrelated user tasks.
