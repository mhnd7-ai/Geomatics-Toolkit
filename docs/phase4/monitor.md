# 4C.4-F7.5 · Census source health

Open Home → Source health (حالة المصادر). Select a row and choose Update selected or set a frequency. Open snapshot opens the active directory with counts.csv, raw data and source.json. Keep personal work outside the managed directory.

* **Discovery.** After a fixed URL fails, look for the same edition on reviewed CAPMAS, NRS, NISRA, US Census, UN or IBGE boundary listings. IBGE SIDRA also has an alternate latest-period route. Only matching HTTPS publisher paths qualify. Try at most two different candidates and require the original SHA-256. Throttling stops further requests. A listing may only contain the broken URL.
* **Detection.** Hover over status for the last fault and year signal. Transport, storage and contract failures are distinguished. New unsupported vintages or schema changes need review. Egyptian counts remain a reviewed transcription checked against a pinned publication.
* **Scheduling.** Off by default. Every six hours, daily or weekly per row while the plugin runs. A minute timer starts one due background task at a time. Cancel stops at a checkpoint. Scheduled updates cover census tables only. Existing layers and boundary files stay untouched.
* **Recovery.** A pinned cached response can supply a missing download. If refresh fails, use the newest valid local snapshot for that scope. Keep two valid generations under census-monitor-v1 in application data. Damaged directories may remain for inspection.
* **Dashboard.** Live, alternative and verified-cache describe retrieval. Fixed-only means a verified edition was available on first use but the catalogue did not confirm its year. Restored means an older verified snapshot remains available after failure. Failed means no usable snapshot. The time is the check time, not the publication date.
* **Integrity.** Reparse raw data, check scope and year, compare every CSV row, then reopen the published directory before updating the active pointer. Ireland uses the CSO series validator for changing editions. A prior cached result does not prove the publisher is currently reachable.

The packaged host test simulates primary failure while fetching the real Brazilian alternative, then combines CSV damage with a simulated catalogue schema failure. Unit tests exercise rejected domains, changed bytes and invalid editions.
