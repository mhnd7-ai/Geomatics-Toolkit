# Measured workloads

Linux, QGIS 3.40.6, shared four-CPU quota, virtual displays. Concurrent processes affected measurements. Times are observations without a speedup claim.

[Screen and search log](screenlog.txt) records six openings per configuration. On 1280×720 light, first opening was 1073.5 ms and the second 104.6 ms. In the same run the synthetic QStringListModel loads for 1k, 10k, 50k and 100k entries took 0.27, 4.11, 42.58 and 22.9 ms. Exact/prefix/substring ranking took 0.84, 13.03, 65.98 and 163.11 ms respectively. Model loading alone does not include drawing or network work.

[Regional timings](regions.json) have median 1.033 s per case including preset, preparation and miniature render after loading boundaries. [GUI timings](gui.json) include navigation, captures, data and optional atlas work. Cancellation to event-loop return in the host suite is logged in [checks](checks.txt), not a native driver interruption guarantee. Isolated map paint, synchronization, warm-up and selector cancellation latencies are not separately measured.
