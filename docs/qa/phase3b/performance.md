# Matched Linux benchmarks

Three new processes per size and stage. Independent medians, before → after. Python 3.12 core comparison of identical sorted survey pairs on a common metre grid, then PyQGIS 3.40.6 XY import, validation and CSV export. Same machine, Phase 3A source tree and Phase 3B optimized engine. Wall clock covers workflow only. CPU seconds cover process startup, generating and checking all rows as well. Linux ru_maxrss and post-check /proc VmRSS (after gc.collect) are sampled differently. Each run checked every ID and output value. Background QA shared the machine during some runs. Small differences are noisy.

| Pipeline | Rows | Wall s | Peak KiB | CPU s | Post-check KiB |
|---|---:|---:|---:|---:|---:|
| core | 10,000 | 0.166 → 0.188 | 37,108 → 31,516 | 0.288 → 0.312 | 36,996 → 31,732 |
| core | 100,000 | 1.942 → 1.896 | 99,280 → 36,112 | 2.149 → 2.118 | 40,736 → 32,744 |
| core | 500,000 | 8.824 → 9.098 | 358,888 → 50,900 | 9.414 → 9.684 | 58,100 → 33,200 |
| core | 1,000,000 | 18.117 → 16.473 | 665,324 → 69,584 | 19.159 → 17.624 | 57,332 → 33,632 |
| core | 2,000,000 | 36.861 → 35.345 | 1,302,640 → 104,676 | 38.889 → 37.684 | 37,028 → 32,816 |
| host | 10,000 | 0.168 → 0.173 | 191,524 → 191,140 | 0.981 → 1.02 | 191,780 → 191,396 |
| host | 100,000 | 1.603 → 1.762 | 243,872 → 232,224 | 2.776 → 2.872 | 224,080 → 223,608 |
| host | 500,000 | 7.74 → 7.973 | 458,732 → 406,212 | 9.842 → 10.347 | 361,568 → 361,212 |
| host | 1,000,000 | 16.142 → 15.975 | 729,608 → 625,904 | 19.581 → 19.597 | 533,524 → 533,172 |
| host | 2,000,000 | 31.994 → 35.952 | 1,271,204 → 1,065,476 | 38.44 → 42.663 | 877,204 → 876,988 |

Raw [before](baseline.txt) and [after](candidate.txt) columns are pipeline, post-check KiB, rows, host copies (host only), seconds, peak KiB, CPU seconds and CSV bytes (core only). Use tests/workflow_benchmark.py N and tests/qgis_benchmark.py N 1 with QT_QPA_PLATFORM=offscreen. The benchmark copies used here additionally sampled post-check VmRSS.

Earlier historical one-million measurements were 19.512 s / 665,652 KiB and 17.267 s / 729,628 KiB. Use this table for paired comparisons. Sorted comparisons retain 37 bytes per row plus buffer overhead. Unsorted input restarts with dictionaries. Native memory layers still retain considerable resident memory after export. These independent processes do not establish long-session stability. Use smaller batches on constrained systems. Cancellation timings in host.txt measure request to Qt loop return for a 50,000-row file at first progress, excluding the delay before that signal.
