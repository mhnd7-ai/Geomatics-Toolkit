# F7.7 · PR 47 audit closure

Start revision 3d98d75a92c13ca9675346b7d112ab3b6c475574. Package version 1.10.1 Experimental. See the [PR evidence and final run links](https://github.com/mhnd7-ai/Geomatics-Toolkit/pull/47) for results by commit. This protocol does not assert success before the runners exit.

## Signal 11

[Two historical failures](../phase4b1/crash-investigation.md) on 5df2729, both after removal, had no final native stacks. [Separate debugger evidence](../phase4b1/native-diagnostics.md) at 1fbdeb8 implicates pooled-thread SQL cleanup while the application waits for workers. The 3.40.6 finished handler captures authentication storage and uses the worker as context. 3.44.16 uses storage as context. No controlled one-change comparison proves causality. See [3.40.6 source](https://github.com/qgis/QGIS/blob/final-3_40_6/src/core/auth/qgsauthconfigurationstoragedb.cpp#L53-L121) and [3.44.16](https://github.com/qgis/QGIS/blob/final-3_44_16/src/core/auth/qgsauthconfigurationstoragedb.cpp#L53-L121).

203ab23 tracked superseded jobs and deferred dialog destruction. 5a5f9b4 moved cancellation observation to the UI thread. ab26877 changed QA preview cleanup only. None establishes the original cause. F7.7 does not change shutdown behavior. If reproduced, retain both logs, capture all native threads with matching symbols and compare the same workload with only the upstream connection context changed. Do not cancel other plugins' tasks.

The local 3.40.6 baseline pilot on 3d98d75 completed one clean and one installed run per mode (six exits 0). For each supported version the PR workflow schedules four shards of 25 pairs from the packaged plugin. Each process has a fresh HOME and profile. The historical probe runs without a startup drain. Normal opens and removes the plugin, stress uses a 500-polygon canvas and five plugin dialog/task cycles, concurrent starts two independent Desktop processes with two dialog/task cycles on the plugin side. Controls share the host and canvas workload but lack plugin operations. This differs from historical variable CPU contention. The task count at unload is application-wide.

Run inside the matching Linux host with Xvfb, replacing SHARD with 0 through 3 and QGIS_VERSION with 34006 or 34416.

```sh
EVIDENCE=$(mktemp -d) SHARD=0 QGIS_VERSION=34006 xvfb-run -a /usr/bin/python3 qa/phase4c4/shutdown77.py
```

Inspect EXIT77 lines for scenario, process return, task count, elapsed seconds and probe completion. Python subprocess reports native SIGSEGV as -11, shell equivalent 139. A timeout is separate. A missing marker or traceback fails even with exit 0. Per-process logs are uploaded for 14 days. A clean sample cannot prove elimination of an intermittent fault.

## Disposition of the reconstructed audit

The [prior matrix](../phase4c4f76/README.md) lists 16 items. A mitigation does not confirm the original severity. No separate verbatim second audit was available. Reassessment follows the supplied closure items.

* M1, M6, M7, L5 were actionable. ID dispatch, scope isolation, bounded stale consent and main-thread lock contention have regression tests. F7.7 separates permanent HTTP/TLS failures, temporary transport, rate limits and invalid metadata. The monitor records discovery errors. Fractional census years must not be truncated.
* M2, M4, L2, L4, L9 concerned privacy, reproducibility, diagnostics, cleanup and artifact policy. GitHub noreply is not a monitored publisher inbox. Runtime hashes cover standalone CI. QGIS supplies its own native dependencies. A partial write identifies a range where the provider cannot identify individual rows. Successful PDF directories must persist. Failed stages and sidecars must not. Tracked historical ZIPs are intentional.
* M3 is intentional. L1 was not reproduced for supported import modes. L3 and L8 were rejected for documented ordering semantics and valid provider metadata. L7 is defensive. A deliberately absent Qt resource exercises the actual theme lookup and compares the fallback image with the packaged PNG.
* M5 and L6 remain bounded. CAPMAS detail is same-host corroboration only. WPGP discovery covers validated country files in the legacy series. Never present it as universal current coverage. IBGE counts now use two explicit 2022 formatting paths instead of last-period selection. Both returned the pinned 3bffd8ee…37a0a in live inspection. Reordering period and variable produced different bytes (f13cbfe7…6194), excluded. A mismatch must fail or use an exact verified archive.

Reproduce with unittest discovery, tests/qgis_workflows.py, tests/qgis_desktop.py and the [thematic matrix](../../../.github/workflows/thematic.yml). Use [F7.6](../phase4c4f76/README.md) for discovery, statistical denominators and offline replay. Windows physical acceptance stays deferred to Phase 4G.

## Native evidence and test-driver follow-up

QGIS commit [7ccba1e](https://github.com/qgis/QGIS/commit/7ccba1eeb96337bef318b37203409aeb8f4a7c7b) confirms a defect in that specific auth callback. Its description explicitly states that the handler ran after storage destruction. This is strong evidence for the separate debugger incident, not a proven explanation for both unsymbolized exits. The old context is still present in the 3.40.6 tag. This audit does not change support or patch the host.

The [first PR campaign](https://github.com/mhnd7-ai/Geomatics-Toolkit/actions/runs/52435607191) deliberately used the historical probe unchanged. The unload marker alone was insufficient. Timeouts occurred in both controls and installed profiles. Example 34006-000-normal-clean logged an active task at removal and an Open Sans installation afterward. Its log did not capture the modal state. [QgisApp::fileExit](https://github.com/qgis/QGIS/blob/final-3_40_6/src/app/qgisapp.cpp#L5682-L5710) asks whether to cancel non-silent tasks and returns even when No is chosen.

The follow-up QA driver keeps the same probe, startup timing, workload, number of processes, package bytes, timeout and exit checks. Only in disposable Desktop profiles it observes the exact English Active Tasks cancellation question, logs its text, clicks No, then requests close again after natural task drain. It never calls cancelAll or answers other dialogs. Both prompt and retry are counted. Unmatched prompts, unfinished workloads, tracebacks, nonzero exits and timeouts fail. The initial local wrapper used __file__ which is unavailable in Desktop --code. The corrected driver passes the probe path explicitly. A real scheduled synthetic task on 3.40.6 triggered the expected prompt, idle retry and exit 0. Six subsequent local pilot processes with the corrected wrapper also exited 0. These smoke tests are separate from both CI matrices.

The current ZIP SHA-256 is 843b83123f45c2e09b839e6eec8197305a3bc6e76d33ec86429025cdf9af884c. Local Python 3.12 passed 157 tests. 3.40.6 passed 99 in PyQGIS and 99 in installed Desktop. Rebuilt ZIP bytes matched. Runtime lock review matched 33 and 55 PyPI hashes for pyproj 3.7.1 and 3.8.0, and two for certifi 2026.11.20. No claim of a bit-for-bit reproducible host OS. Local Bandit -ll -ii, Ruff E9/F, pip check and pip-audit of the 3.12 runtime passed. Three 100k ordered imports had median 0.695 s. Rerunning editions76.py verified the five tabular scopes listed in F7.6. Discovery76.py replayed all six legacy WPGP catalogues offline.

[Optional QGIS 3.40.6 native backport and regression test](../../../qgis/backports/3406/README.md). The shutdown results above refer to stock hosts.
