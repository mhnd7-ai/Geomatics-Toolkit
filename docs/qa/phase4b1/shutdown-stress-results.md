# Desktop stress ledger

Debian Linux QGIS 3.40.6 Xvfb. [Harness](../../../qa/phase4b1/compare.sh) · [probe](../../../qa/phase4b1/probe.py). Each ten-run sequence uses two idle and eight loaded exits, with a common 500-polygon independent canvas for loaded cases. Only the two 1.10 builds support the dialog, repeated picks and synthetic pending jobs. Therefore control workloads differ. Wall medians span startup through exit and include contention, not isolated shutdown.

Campaign | Attempts | Normal | Signal 11 | Timeout | Median wall seconds
---|---:|---:|---:|---:|---
[No plugin](runs.txt) |10|10|0|0|10.5
1.9.1 |10|10|0|0|8.5
1.10.0 |10|10|0|0|7.5
Early lifecycle build before streaming |10|10|0|0|11.5
[5df2729 batch 1](endruns.txt) |10|9|1|0|33
5df2729 batch 2 |10|9|1|0|20.5

Separate [single Desktop process](stress.txt) at 1fbdeb8 exited normally. [Script](../../../qa/phase4b1/stress.py) completed 50 load/unload and active cancellation cycles, 100 dialog openings and polygon picks, 100 offline toggle pairs, 20 injected failures with successful recovery, 34 positive isDrawing observations before removal. Assertions checked task drain, widget deletion, no late completion and provider removal. Median unload to observed idle was 215.925 ms. These are synthetic picks, not 100 country downloads. No exhaustive enumeration of temporary files. [GDB](native-diagnostics.md) campaigns counted separately.

An auxiliary no-plugin probe on fresh empty profiles tried reading the empty authentication configuration from a scheduled task. All five iterations (including instrumented variants) timed out at 100 seconds, code 124. [Last trace](diagnostic-timeout.txt) reached submission but did not log worker entry. This diagnostic is inconclusive and must not run on user profiles. It is distinct from the original timeout and signal 11.

A separate [rendering and task control](../../../qa/phase4b1/pool.py) without Survey Tools started 15 native-scheduled Python workers across five additional fresh processes. [5/5 exited 0](task-control.txt). Their short geometry jobs and cancellation timing differ from the plugin. They do not isolate the responsible component.
