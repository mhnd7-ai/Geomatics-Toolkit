# Performance and memory observations

Linux Debian 13, system Python 3.13, QGIS 3.40.6, synthetic data. Each size used three independent processes per build. Medians follow. Use QT_QPA_PLATFORM=offscreen /usr/bin/python3 tests/qgis_benchmark.py N 1 1 and python tests/excel_benchmark.py N. Peak and post-run RSS in KiB, elapsed and CPU in seconds. The XY timer covers Processing, CPU also covers setup, input generation and accuracy checks. XLSX CPU and wall time cover writing, with memory sampled before verification.

| Rows | 3C XY | 3D XY | 3C peak | 3D peak | 3D CPU | XLSX | XLSX CPU | XLSX peak | XLSX post |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 10000 | 0.153 | 0.141 | 191092 | 194116 | 0.878 | 0.058 | 0.058 | 13980 | 13912 |
| 100000 | 1.404 | 1.545 | 232268 | 235364 | 2.567 | 0.508 | 0.508 | 13980 | 13912 |
| 500000 | 7.409 | 7.762 | 406304 | 409452 | 9.805 | 2.661 | 2.653 | 13980 | 13916 |
| 1000000 | 15.305 | 16.233 | 626168 | 629116 | 19.694 | 5.181 | 5.176 | 13980 | 13916 |
| 2000000 | 30.072 | 33.709 | 1065372 | 1068452 | 40.171 | 10.369 | 10.352 | 13980 | 13920 |

[Baseline](baseline-xy.txt) · [Candidate](candidate-xy.txt) · [XLSX](xlsx.txt) · [Alternating 2M control](paired-xy.txt)

Baseline uses the 3C tree shared by fa80fde and c702913. The first candidate sweep overlapped Desktop stress work and some intermediate development. The separate 2M check alternated 3C then 3D three times without Desktop cycling. Median 29.866 → 31.207 s (+4.49%), 1,065,572 → 1,068,380 KiB peak, 877,064 → 879,556 KiB after collection. The reference and candidate timings differ. No causal attribution or improvement claimed. Recheck on dedicated hardware. Sweeps exercise the existing XY pipeline and streaming exporter, not the entire wizard or every later UI edit. A million unique vertices or large spatial indexes still require substantial memory. Avoid high-density proximity tests on a low-memory laptop.

Row-by-row assertions checked IDs and XY. XLSX verification parsed generated XML cell text, including split sheets above 1,048,575 data rows. [Independent openpyxl](excel-reader.txt) checked all 12 shipped workbooks. The XML test and the workbook test have different scope.

[Recovery benchmark](resume.txt) interrupts project B before the population report, then resumes from recorded dependencies. Median 0.27545 s to finish, including 0.18618 s for the four-page atlas and 0.01742 s for the population report including map, CSV, JSON and XLSX. Run /usr/bin/python3 qa/phase3d/measure.py. Cancellation to event-loop return measured 8.03 ms during the instrumented synthetic host run. Native steps and large file hashing can take longer. Simulated interruption and fault injection do not establish resilience to power loss.
