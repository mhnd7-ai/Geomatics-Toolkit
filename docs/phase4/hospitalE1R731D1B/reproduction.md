# D1-B reproducibility

Use an isolated QGIS Python on Linux, empty cache/profile per run, and the [D1-A prerequisites](../hospitalE1R731D1A/reproduction.md). Use only the eleven development source PDFs (see [hashes](input-hashes.txt)). No annotations are needed during inference. Original and raster runs are separate. Raster inputs use all pages. Container timestamps can change their PDF digests. The measurement here shared identical raster bytes across both versions. Run each document in a fresh process. The model check uses a generated synthetic control, separate from statistical scoring.

From the checkout:

```sh
python -m unittest discover -v
python scripts/build_plugin.py dist
/usr/bin/python3 scripts/build_plugin.py "$SECOND"
cmp dist/survey_tools-1.10.1.zip "$SECOND/survey_tools-1.10.1.zip"
unzip -qt dist/survey_tools-1.10.1.zip
unzip -q dist/survey_tools-1.10.1.zip -d "$PKG"
export Q=qa/phase4c4 PYTHONPATH="$PKG:/usr/share/qgis/python/plugins"
export QT_QPA_PLATFORM=offscreen OMP_THREAD_LIMIT=1
"$WORKER" "$Q/worker_r731d.py"
# Run for VERSION=340 and 344, with an absolute worker path for that runtime.
/usr/bin/python3 "$Q/replay_d1a.py" "$INPUTS" "$OUT" --version "$VERSION" --worker "$WORKER" --trace-d1b
# After collecting both runtimes:
for v in 340 344; do
  /usr/bin/python3 "$Q/score_r72.py" "$OUT/$v/hist" "$REPORT/q$v" processing
done
/usr/bin/python3 "$Q/score_d1a.py" "$OUT" "$REPORT"
/usr/bin/python3 "$Q/audit_d1b.py" "$INPUTS" "$REPORT"
/usr/bin/python3 "$Q/verify_r731d.py"
/usr/bin/python3 "$Q/recover_my_d1b.py"
# QA only, with PyArrow installed in an isolated Python
python "$Q/verify_my_beds.py" hospital_beds.csv hospital_beds.parquet
```

Alternatively, use the same generated input directory in both isolated environments. With the extracted plugin first on PYTHONPATH, run measure_r72.py INPUT ISO processing DEST for historical cases and run_d1b.py INPUT NAME OUTPUT_DIRECTORY for each file in score_d1a.FILES. Set SURVEY_DOCUMENT_PYTHON only for worker-enabled processes. The diagnostic harness times real calls, without replacing the returned model data. The reference scorer is unchanged from D1-A. No-fields in Mexico is stored as an error with zero returned rows, never credited as a true positive. Use the same scorer on the committed review JSON by supplying this evidence directory as OUT with a separate empty REPORT. Generated CSV and JSON contain review evidence, not accepted observations.

The test machines share CPU resources. Elapsed time is the sum of individual process wall measurements including loading and page discovery, excluding test-fixture raster generation. CPU time includes child processes. Peak RSS is a maximum per process, not an additive or simultaneous process-tree measurement. Worker startup/inference observations are not controlled speed claims. Historical enhanced Processing is a separate benchmark from adaptive document processing.

The Malaysia control requires live official storage. CSV and Parquet can be obtained from the exact storage URLs in [the download receipt](malaysia.jsonl). A changed edition must be checked separately. Successful cached reads are not live tests.

## Linux acceptance environment

QGIS 3.40.6 (Debian), QGIS 3.44.16 (Ubuntu Noble QGIS image under an isolated mount/PID namespace with procfs), Python 3.13 and 3.12 respectively. Tesseract 5.5, matching [D1-A pack fingerprints](../hospitalE1R731D1A/runtime.txt), pdftoppm 26.05 and pdftotext 25.03. Xvfb 1600×1000, clean profiles, the plugin ZIP unpacked under the profile, tests/qgis_desktop.py via --code. See [3.40 suite](desktop340.txt), [process](native340.log.txt), [3.44 suite](desktop344.txt), [process](native344.log.txt) and [test summary](tests.txt). Two earlier 3.44 environment setup failures before the final ZIP lacked qgis/import_survey_points.py and subsequently layout_pdfs.py in the isolated root. Both existing files were copied from the checkout. No tests were changed.

The 3.40.6 final ZIP run on a loaded host passed 99 in-process checks, completed kit, unload and reload checks, then the native process exited 139. This is a **failed Desktop run**. The processing modules changed here do not own QGIS shutdown, but the log cannot identify the failing object or prove an upstream defect. The sequence resembles the [historical incident](../../qa/phase4b1/crash-investigation.md). There was no native stack for this specific failure. Three [GDB follow-ups](gdb340.txt) with clean profiles (one then two concurrent) returned 0. GDB 16.3 used --return-child-result, normal ASLR, SIGSEGV stop/print/pass and would collect bt 36 and thread apply all bt 8 before continuing. No SIGSEGV was observed under GDB. Timing may change under instrumentation. Preserve this as a separate blocker pending native isolation. Compare empty host and loaded profile under the same load, using identical symbols and lifecycle tracing. Do not infer that a passing rerun fixes the crash.

## CI follow-up

The [first D1-B pull-request run](https://github.com/mhnd7-ai/Geomatics-Toolkit/actions/runs/53237032094) and [push run](https://github.com/mhnd7-ai/Geomatics-Toolkit/actions/runs/53237026282) completed Malaysia recovery and Brazilian paired offline checks. Both 3.44 world jobs succeeded. Both 3.40 world jobs reached the 15-minute job limit during the remaining live checks. The world job cap now allows 30 minutes including Debian setup. No assertions, request budgets or test matrices were relaxed. All eight PR shutdown shards succeeded on that checkpoint, which does not erase the local 139.
A subsequent ordinary clean-profile repeat exited 0. See the last section of gdb340.txt. Counting only this final ZIP, four clean 3.40 exits and one crash were observed, including three debugger runs. This is a diagnostic series, not an estimate of the crash rate.
