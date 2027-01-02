# Hospital E1-R7.3.1-D1-B.1-A | Native shutdown handoff

See the [follow-up task identity and deletion trace](followup.md) for five additional full runs and the stricter external verifier.
**UNRESOLVED.** The [original D1-B native exit](../hospitalE1R731D1B/native340.log.txt) followed [99 successful checks](../hospitalE1R731D1B/desktop340.txt). No faulting stack accompanies that exit. We did not reproduce SIGSEGV in this targeted comparison. No root cause or safe version exemption has been established. Keep merge blocked.

Baseline 1699f58fab54bff6b0ce05896d652fb784ea2468. Instrumentation 65143b4, production and ZIP 5aa7a39f3db7dea5c44c76ab002ce90699e6f29b, shared workload and GDB 811d69b. For the evidence revision use `git log -1 --format=%H -- docs/phase4/hospitalE1R731D1B1A/README.md` on the PR branch. PR #49 carries the delivery SHA.

## What failed independently

- [Before](red.txt) and [after](green.txt) on PyQGIS 3.40.6. Repeating unload after deferred deletion touched an invalid QAction. SurveyTools now detaches its four slots, releases references and guards repeated initGui. Two successive retiring editors could release a provider while a newer runner still held it. The ordering test uses a private mock registry with real SurveyProvider. Per-editor leases and registry identity checks prevent premature and duplicate removal. A registration collision now fails explicitly. Real cancellation is also exercised by test_active_editor_unload.
- The isolated optional model process received SIGKILL on a successful response in [A](aiA.txt) and [B](aiB.txt). LocalModels.stop now closes stdin and allows two seconds for EOF, then kills only its own stuck subprocess with a bounded wait. The worker returned 0 on both revised hosts. This was a child process, distinct from the SIGSEGV in the QGIS parent. The old D1-B Desktop suite did not invoke that optional diagnostic.
- The old test printed PASSED before project cleanup. Existing Linux shell checks did also check the process code. Desktop now logs intermediate milestones only. The external verifier requires a nonempty successful suite, final provider removal, project clearance, aboutToQuit and normal exit. Separate fresh directories protect failed attempts. An exception is recorded and the window closes through Qt. Timeout and post-marker failures are tested independently with controlled children, including synthetic status 139. In runs.json exit_code is the observed launcher result, including negative signals when directly observable. For instrumented attempts process.json is authoritative over the outer shell's exitcode line (wrapper status and rounded seconds).

## Targeted comparisons

[Machine-readable results](runs.json). Every name below corresponds to a same-name .txt file containing actual logs. 15 complete Desktop exits at 0, five separate stock exits at 0, zero native crashes or timeouts. One setup failure [original](original.txt) returned 1 when unzip lacked its parent directory and the package-path assertion rejected the source import. It is excluded from full runs. An earlier missing time utility prevented launch. Volatile workspace logs from before host restart were unavailable and are not counted.

|Host|Run identifiers|Workload|
|---|---|---|
|3.40.6|first, origg|Unmodified B, ordinary and GDB, 99 tests, original marker plus actual external status|
|3.40.6|liteA, liteB|Concurrent D1-A and D1-B, 99 each plus registered synthetic 2-page scan|
|3.40.6|aiA, aiB|Same with separate real local inference, B under GDB|
|3.40.6|clean, clean2, clean3, auth1, sharedClean|Stock --noplugins render and cancellation. auth1 read an empty disposable auth store under GDB|
|3.40.6|finalLite, finalAI, trace1|Corrected 101 each plus scan. AI under GDB. trace1 separately traced destructors without AI|
|3.40.6|sharedA, sharedB, sharedC|Concurrent with sharedClean, identical extra render/cancel control before unload, original 99 for A/B and 101 for C|
|3.40.6|normal|Corrected ordinary Desktop 101 without extra scan|
|3.44.16|plain344, ai344|Corrected 101 each plus scan with and without extra inference, concurrent|

All plugin runs used isolated installed ZIPs, real plugin dialogs, Processing, cancellation, project reads, exports, reload, provider removal and main-window close. A and B are package comparisons on the D1-B suite. Controls cannot run plugin assertions. Workloads are not timing-equivalent across modes. Resource numbers are Linux child rusage maxima in KiB including wrappers, not summed RAM. Earlier runs had only shell elapsed seconds. [391 Python checks](tests2.txt), standalone [101 on 340](pyq.txt) and [101 on 344](pyq344.txt). No official data or evaluation documents required.

## Native evidence and ownership audit

[Trace with plugin](trace1.txt) and [without](auth1.txt) hit the authentication storage destructor on thread 1 before the task manager destructor. Neither hit FINISHED_LOCK at the historical QMutex call. The [earlier worker cleanup path](../../qa/phase4b1/native-diagnostics.md) remains a hypothesis. Timing, unrelated host tasks and prior memory corruption remain possible. No new faulting thread or core. The sandbox lacked /proc/sys/kernel/core_pattern. The Debian library had exported symbols, not full source-level locals.

- In normal and OCR runs a global Loading SurveyLab.qgz task from tests/qgis_kit.py remained listed at probe completion, with zero global pool threads active and only MainThread in Python. In shared runs the count was zero. Both exited normally. Do not cancel global tasks or treat a snapshot as proof of a leak.
- WorkflowDialog holds the runner, context and feedback through cancellation and uses a GUI reaper. Globe dialog invalidates generations, stops timers, cancels owned tasks and detaches its private canvas after stopping rendering. Health and freshness callbacks check owner validity and job identity. These are cooperative paths. No proof that arbitrary native calls will finish before application shutdown.
- Cache guards are scoped in geo_store, SQLite connections use closing in hospital_state and hospital_engine. No live network callbacks were required in these runs. No observed GDAL or SQLite stack implicates plugin cleanup. File-handle exhaustion and delayed network callbacks were not exhaustively tested. No host thread pool, auth settings or QGIS code changed.
- Next diagnostic comparison should retain complete Desktop logs and fault stacks, stratify by outstanding project-load task and concurrency, compare stock render/cancel with the same extra workload on both packages, and trace worker completion with matching debug symbols. Do not combine lightweight cycles with full lifecycle counts.

## Reproduction

Debian 13.7, QGIS 3.40.6+dfsg-1, Qt 5.15.15, GDAL 3.10.3, Python 3.13.5, GDB 16.3. Second host used the linux/amd64 qgis/qgis:3.44.16-noble root filesystem in an isolated user/PID namespace, Python 3.12.3. Xvfb 1600x1000x24, Poppler 25.03, English Tesseract. Python checks ran under 3.12.14. Optional worker used isolated Python 3.12, rapid-table 0.3.0, rapidocr-onnxruntime 1.4.4 and onnxruntime 1.22.1 with verified weights. Worker challenge runs inference on the first rendered synthetic page separately from the registered OCR algorithm.

```bash
set -eu
python -m unittest discover -v
python scripts/build_plugin.py dist
second=$(mktemp -d)
/usr/bin/python3 scripts/build_plugin.py "$second"
cmp "$second/survey_tools-1.10.1.zip" dist/survey_tools-1.10.1.zip
unzip -qt dist/survey_tools-1.10.1.zip
export QA_ROOT="$PWD" QA_EVIDENCE="$(mktemp -d)"
export HOME="$QA_EVIDENCE" QT_QPA_PLATFORM=xcb PYTHONFAULTHANDLER=1 OMP_THREAD_LIMIT=1
export QA_PLUGIN="$HOME/profile/profiles/default/python/plugins/survey_tools"
export PYTHONPATH=/usr/lib/python3/dist-packages
mkdir -p "$(dirname "$QA_PLUGIN")"
unzip -q dist/survey_tools-1.10.1.zip -d "$(dirname "$QA_PLUGIN")"
# Optional QA_EXTRACTION=lite or worker (set SURVEY_DOCUMENT_PYTHON for worker)
# Optional QA_SHARED_CONTROL=1. Leave unset for the original workload.
python3 tests/desktop_process.py 240 xvfb-run -a qgis --nologo --noversioncheck \
  --profiles-path "$HOME/profile" --code "$PWD/tests/qgis_desktop.py"
```

Use a fresh directory for every launch. For GDB replace qgis with `gdb -nx --return-child-result -batch -x docs/phase4/hospitalE1R731D1B1A/catch.gdb --args /usr/bin/qgis.bin`. Use trace340.gdb only on matching amd64 libqgis_core.so.3.40.6 SHA-256 a788b6b8f0983c7d930f1b2a8609e57a1464eb38511240e3acb5a881c8d47c7d. For stock controls omit unzip and the plugin verifier, use timeout 100 xvfb-run -a qgis --noplugins with the same profile flags and tests/desktop_control.py. Require CONTROL_DONE and exit 0. QA_AUTH_CONTROL=1 requires a fresh empty profile. For previous ZIPs use git show REV:dist/survey_tools-1.10.1.zip and the D1-B tests/qgis_workflows.py in a scratch checkout.

|Package|SHA-256|
|---|---|
|8cf449e D1-A|fab7bc374c1b80481ad41e57ef12fb3f9cf1166477a35f4468b28d5921f77ac9|
|1699f58 D1-B|7f98ecb3e4a52a2aed6abefa532e1f4f013f841cbd7dfa026d10f6fdcf6bcbc4|
|5aa7a39 Experimental|9426e49563d791a062e793513edf89dcd07244c01e661d49a24b2d1ac6363180|
