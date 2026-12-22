# Memory observations

[Low-memory import results](perf.txt) are rows, wall seconds, CPU seconds, peak KiB and output bytes after the version and profile. qa/phase4a1/benchmark.py ran in separate processes with a 2 GiB address-space limit and OPENBLAS_NUM_THREADS=1. 10k, 100k, 500k and 1M synthetic features took 0.501, 5.748, 65.602 and 122.796 seconds. Peaks were 189888, 205308, 219768 and 236232 KiB. These are engine imports, not a million simultaneous displayed shapes. One observation each.

The 90-region process reached 461588 KiB. See each GUI process high-water mark in gui.json. Six light 720p opening cycles rose from 232688 to 234864 KiB peak and plateaued during the sample. A high-water mark cannot establish leak freedom. Buffer budgets do not constrain native renderers.
