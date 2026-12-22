# Constrained import

Set OPENBLAS_NUM_THREADS=1 and Linux ulimit -v 2097152 in a subshell. Run /usr/bin/python3 qa/phase4a1/benchmark.py ROWS PROFILE in a new process. Low requests 32 MiB and 256 elements, balanced 96 and 1024, high 256 and 4096. Custom memory_mb 8–1024 and chunk 1–16384. These size specific buffers, SQLite pages, identity spill thresholds and native operations. They are not application-wide quotas. Execution remains serial per job. Temporary disk and outputs need space. Check [timing log](timing.txt).

Rows | 1.9.0 peak KiB | Balanced KiB | Low KiB | Result bytes
---|---|---|---|---
10000 | 188628 | 190488 | 190572 | 1208320
100000 | 214500 | 208796 | 206000 | 11427840
500000 | 318272 | 234712 | 219748 | 57565184
1000000 | unmeasured | 253264 | 236780 | 114753536

100k uses medians. 10k and 1M use the earlier constrained run. One million rows took 67.009 s balanced and 65.228 s low. Counts, validity and zero duplicate geometries were checked for every size. Equivalent checked statistics and file sizes do not prove byte identity. QGIS layers, GDAL internals and spatial indexes can exceed profile buffers. Cold regional extracts, broad joins and oversized zones can require substantial working space.
