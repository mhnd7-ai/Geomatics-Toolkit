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
