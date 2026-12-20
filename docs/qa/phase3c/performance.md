# XY regression investigation

Three independent processes per size on Linux, QGIS 3.40.6. Run tests/qgis_benchmark.py N 1 with QT_QPA_PLATFORM=offscreen. Import, validate and export one CSV. The measurement harness additionally sampled /proc/self/status VmRSS after garbage collection. Full row-by-row ID and coordinate comparison after timing. Order B/C, C/B, B/C. B is 1732ebc, tree identical to merged c7a109e. C includes the geometry-only request. Three supplementary 2M controls ran against 16f9f33, the pre-3B tree. Other QA work shared CPU with some runs. Interpret small differences as noise. CPU seconds include startup, generation and comparison.

| Rows | 3B median s | 3C median s | Change | Peak KiB B → C | CPU s B → C | Post-check KiB B → C |
|---:|---:|---:|---:|---|---|---|
| 10,000 | 0.159 | 0.207 | +30.19% | 191,080 → 191,204 | 0.907 → 1.142 | 191,400 → 191,424 |
| 100,000 | 1.586 | 1.515 | -4.48% | 232,236 → 232,260 | 2.499 → 2.552 | 223,616 → 223,696 |
| 500,000 | 7.545 | 8.137 | +7.85% | 406,428 → 406,408 | 9.628 → 10.129 | 361,212 → 360,292 |
| 1,000,000 | 14.64 | 14.432 | -1.42% | 626,072 → 626,144 | 17.853 → 17.65 | 533,164 → 533,200 |
| 2,000,000 | 29.99 | 31.141 | +3.84% | 1,065,416 → 1,065,324 | 36.292 → 37.459 | 877,044 → 877,012 |

Historical 3A → 3B times of 31.994 → 35.952 seconds showed a 12.4% slowdown. Fresh 3A median 37.985 seconds, 1,271,264 peak KiB. Current 3B vs 3A -21.05%, current 3C vs 3A -18.02%. [Raw data](measurements.csv). The original timings are not directly comparable with a different run.

A separate cProfile run on 100k rows attributed 1.075 s to import, 0.823 s to validation and 0.862 s to export. Profiling adds overhead. Validation needs geometry and feature ID only, so the candidate requests no attributes. Memory layers still hold all features and duplicate tracking grows with unique positions. These runs do not establish one cause for the historical slowdown. No tolerance, type or precision changes were used to reduce time.

[Twenty successive 10k batches](retention.txt) and [three successive three-file batches](batches.txt) ran in one process per series. Columns are rows per file, copies, wall seconds, process peak KiB and cumulative CPU seconds, followed by post-run RSS. RSS rose by 156 KiB from first to last in the 20-run series. A short series cannot rule out long-term retention.
