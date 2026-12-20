# Local performance evidence

Linux, QGIS 3.40.6, system Python 3.13. [Benchmark](../../../qa/v181/benchmark.py) arguments ROWS 1 1. Three independent processes at each size on [merged-equivalent sources](base-xy.txt) and [optimized XY path](candidate-xy.txt). Medians below. Wall time covers Processing. CPU and peak RSS cover the whole process including startup and independent readback of every ID and coordinate. Final RSS follows garbage collection. Some runs overlapped other QA on this shared machine. Timing is observational. Subsequent report-only fix does not participate in XY.

| Rows | Wall seconds before → after | CPU seconds | Peak KiB | After GC KiB | CSV bytes |
|---:|---:|---:|---:|---:|---:|
| 10k | 0.158 → 0.138 | 0.884 → 0.836 | 194164 → 194272 | 194524 → 194556 | 196402 |
| 100k | 1.520 → 1.443 | 2.517 → 2.347 | 235376 → 235236 | 226300 → 226240 | 2072903 |
| 500k | 6.945 → 7.595 | 8.844 → 10.136 | 409440 → 409520 | 363736 → 363712 | 10808903 |
| 1M | 15.584 → 12.801 | 19.073 → 15.835 | 629152 → 629168 | 535772 → 535704 | 21788904 |
| 2M | 31.502 → 26.811 | 36.990 → 32.243 | 1068464 → 1068604 | 879644 → 879556 | 44916904 |

100k cProfile identified import_points, iter_issues and attributes as the leading Python functions. Replaced per-row dictionary construction and repeated field lookup with validated header offsets and cached fields. Kept finite, domain, column and identifier checks. The 500k slowdown did not repeat in a separate [alternating series](paired.txt) with medians 7.590 (d, base) and 7.061 (e, candidate). 2M wall median decreased 14.9% locally. Peak grew 140 KiB. No material memory improvement. Historical 3C 29.866 and 3D 31.207 are context only. Resident memory after GC includes native allocator retention. No proof of leak freedom.

## Project runs

[Three runs](projects.txt) per size using [stress.py](../../../qa/v181/stress.py). Wall seconds at 1k / 10k observations, schools or parcels. A 0.618 / 4.407, B 0.477 / 2.007, C 1.186 / 10.938 and D 0.361 / 2.835. Checked Z, service allocation, five corners per closed ring and all-review classifications. These are synthetic grids, not irregular cadastral surveys. Median ETA calculation 4.44 microseconds per refresh, excluding UI painting and signal handling. Linux RSS sampling occurs twice per second.

[Three recovery runs](resume.txt) median 0.245 s including a four-page atlas (0.163 s) and population report (0.0187 s). [Fresh process restart](restart.txt) 0.989 s including interpreter and host initialization. See host.txt for Qt cancellation latency in one controlled case. Native operations can take longer. [Excel boundary](large-excel.txt) wrote 1,048,577 rows and independently checked every ID and missing or negative height across two data sheets. Verify with test-only openpyxl and qa/v181/large_excel.py.
