# Clip stage measurements

Debian Linux x86-64, 4 CPU cgroup quota, 16 GiB cgroup memory, QGIS 3.40.6, system Python 3.13. [Probe](../../../qa/phase4b1/stream.py) ran on extracted 1.10.0 then 1.10.1 (1fbdeb8) in separate processes, using the low profile chunk size 256. The synthetic XY iterator deliberately returns every point. Exact membership, ordering and integer IDs were checked for the retained half. Wall seconds include consumption, not package startup or disk export. Shared CPU load varied considerably. Single observations, no median or claim of sustained throughput gain.

Rows | Old s | Stream s | Old peak KiB | Stream peak KiB
---|---:|---:|---:|---:
10,000 |1.5051|0.7615|181240|179328
100,000 |5.2409|3.6335|194524|179140
500,000 |46.0246|26.0769|253752|179368
1,000,000 |61.3185|40.2367|328248|179136

[Raw log](clip.txt). On the first 90-sample streaming replay (1fbdeb8) median regional wall time was 5.2225 s versus 4.7155 s in the historical run. Maximum process high-water marks were 336816 versus 336808 KiB. Concurrent workloads differed. No attribution of that slowdown to a specific change. Catalog model and search timings are in [displays](displays.txt). Native initialization, rendering, shutdown and storage timings were not separated reliably for every stage.

Final 5df2729 [offline matrix](controls.json) median 6.58 s vs historical 4.7155 s. Maximum process high water 336676 vs 336808 KiB. The new run shared resources with other campaigns. This is a slower observed replay, not an isolated attribution to the patch. [Opening measurements](displays.txt) and [process medians](shutdown-stress-results.md) include host variability. No paired phase-by-phase timing for providers, status, render or export.
