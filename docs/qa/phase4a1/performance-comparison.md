# Before and after

Debian Linux x86_64, AMD EPYC 9V74, cgroup 4 CPUs and 16 GiB. QGIS 3.40.6, GDAL 3.10, Python 3.13. Shared compute. Times in seconds. [Raw measurements](timing.txt) give QGIS, optional profile, rows, wall seconds, CPU seconds, process peak KiB and output bytes. First three rows baseline, next eight constrained development runs, last eleven alternating 100k and single 500k checks after tuning spill thresholds. Load varied substantially. [Memory details](memory-benchmarks.md).

At 100k the three-run medians were 3.214 baseline, 4.335 balanced and 8.524 low. At 500k the initial baseline was 17.354, then 26.553 balanced and 31.084 low. Disk-backed exact hash checks reduce peak memory at the cost of insert and lookup overhead. This is a real throughput tradeoff. No blanket CPU improvement.

Same cached Egyptian PBF, service selection only. The baseline decoded in 80.601 seconds. A low profile selection built in 68.605 seconds, then took 0.451, 0.321 and 0.439 seconds to verify and reuse, median 0.439. All four produced 511 features with the same GeoPackage digest. Peak RSS of this sequence 500336 KiB. Derived cache used 576 KiB allocated. Single cold measurements are insufficient to attribute a speedup to decoding. The reuse result excludes subsequent spatial operations and rendering. [Reuse log](reuse.txt).
