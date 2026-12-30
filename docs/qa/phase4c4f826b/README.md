# F8.2.6-B · v1.10.1 Experimental

Compare [Phase A](../../phase4/coverage826/) at 76eac2a with the
[2026-12-29 capture](../../phase4/coverage826b/). This is a mix of cached
and online public data, not 195 national statistical services.
[Workflow and limits](../../phase4/refresh826b.md).

## Coverage and vintage

195 scoped countries. Population 195, beds rate 191, doctors and nurses/midwives
192 each, primary GER 193, unchanged. Hospital series 68 → 71 (6 → 13 direct,
62 → 58 international compilations). Missing 127 → 124. Bahrain NHRA 2025
10 + 24, Qatar 2024 15 + 12, Oman Health Facts 2024 94. Government and
private sums are derived, not independently published totals. Public sector
alone is insufficient. Registry rows and mapped features are separate.

|Country|Previous year/count|New year/count|
|---|---|---|
|ARM|2014 / 130|2025 / 117|
|AZE|2014 / 566|2024 / 350|
|BLR|2014 / 641|2024 / 564|
|GEO|2014 / 260|2024 / 239|
|KAZ|2014 / 911|2024 / 830|
|KGZ|2014 / 142|2024 / 186|
|RUS|2013 / 5006|2024 / 5044|
|TJK|2014 / 467|2024 / 608|
|UZB|2014 / 604|2024-01-01 / 1432|

CIS-Stat table 3.1 pp.73–74 counts inpatient institutions, potentially
including dispensaries. Do not compare directly across definitions. Prefer
the national dated Uzbek release over a different end-year figure of 1972.
See hospital_updates.py and sources.json for exact locators and hashes.

16 pre-2021 hospital observations reduced to seven. SWE 2003 (81) is the
last of 24 exact OECD points. The 66 emergency hospitals in 2022 are a subset.
AND 2009 remains because a 2025 overview does not date the observation.
MKD 2020 remains because staffing, beds and partial specialist groups do
not provide a complete replacement. BIH 2013, MCO, SMR and TKM 2014 still
lack a verified newer equivalent. No dates advanced on the basis of retrieval.

Across 12,751 matrix rows, 6,083 values include 36 review rows. 4,050 values
lack observation years. Over-five-year values 251 → 242 (before 2008 27 → 27,
2008–2014 81 → 72, 2015–2020 143 → 143). Remaining counts by indicator and
all missing hospital codes are in sources.json. The 34,070 national series
points preserve alternative definitions. Not every regional series is historical.

42 non-HOT routes include five discovery/catalogue responses (CAPMAS, CMS,
Bahrain, PAHO and HDX), 37 statistical inputs including edition-specific
transcriptions. 195 HOT receipts use one optional mapped-data connector.
190 office and five contextual links are referrals. Discovery does not
automatically approve unfamiliar releases. Bangladesh file.mofa.gov.bd
timed out. Thailand spd.moph.go.th returned a protection page. UAE can
replay a labelled reviewed FCSC edition during outages. India's RBI Table
24 government hospital sum 38,593 versus 36,626 has a difference of 1,967.
All six differences match Andhra Pradesh. That coincidence does not authorize
dropping it. All 36 rows stay flagged.

35 countries have 3,781 regional rows including India. Among the requested
26, EGY 27, SAU 4, JOR 60, NGA 3188, IND 36 flagged, IDN 114, SWE 8,
FRA 27, USA 56, BRA 27 and AUS 8 have regional statistics. Geometry tests
cover all 26 including every Egyptian governorate and Alexandria. Natural
Earth 5.1.1 is a reference sample, not proof of matching census vintage.

## Reproduction and local observations

Run from the root with PYTHONPATH=. and the same provider snapshots. Use a
new destination each time. Online replay contacts providers including HOT.
Raw provider files are not redistributed. Frozen CI uses the committed
compressed matrix and geometries without network access.

    python -m unittest discover -v
    python qa/phase4c4/audit826b.py CACHE NEW_DIRECTORY --offline
    python qa/phase4c4/contention826b.py CACHE
    python scripts/build_plugin.py dist
    python -m zipfile -e dist/survey_tools-1.10.1.zip /tmp/package
    export PYTHONPATH=/tmp/package:$PWD/qa/phase4c2:/usr/share/qgis/python/plugins QT_QPA_PLATFORM=offscreen
    /usr/bin/python3 qa/phase4c4/frozen826b.py
    /usr/bin/python3 tests/qgis_workflows.py
    /usr/bin/python3 qa/phase4c4/host.py

Linux local 208 standalone tests, 99 QGIS 3.40.6 workflow tests and a repeat
of 99 in Desktop/Xvfb with plugin reload, removal and exit 0. Packaged offline
Processing checked seven regional feeds and 71 hospital totals. Bandit medium
severity/confidence scan of survey_tools clean. Two ZIP builds compared equal,
CRC passed. SHA-256 d30e567349bf02e122c16a2c3944c197f6454dc7fb0c470d2d077db17caccdae.

With the Phase A writer lock held, an offline reader returned only the
archived Egypt hospital series and 30 feed failures. B replayed four byte-equal
CSVs under a separate lock holder in 11.875 s. Offline statistical refresh
without HOT took 10.359 s (5,249 accepted, 36 review), hospitals 0.939 s,
Jordan hospitals 0.106 s, Linux process high-water RSS 70,604 KiB. Single
runs, not platform limits. test_refresh826b.py exercises generation swaps,
reader isolation, controlled transport failures, conditional revalidation
and process exit 23 mid-transaction. Real Bahrain manual, repeated manual
(OECD revalidated), then offline returned 34 throughout. Scheduling tests
inject the worker result. No prolonged real outage or power-cut test.

Both CI versions must reproduce 6047 current and 36 quarantined, digest
a7cfc82305496da9d3087fc122e55a84a13c0b0c91bca74ff2a98702c033b2e8.
This checks ingestion of identical inputs, not identical live downloads.
Phase A's 36-row difference corresponds to the optional India extraction.
A one-country difference cannot be attributed to QGIS from totals alone.
See the PR run logs for changing endpoint failures and platform results.

## Failure isolation

[Phase A CI](https://github.com/mhnd7-ai/Geomatics-Toolkit/actions/runs/52605183484)
recorded CAPMAS and Indian RBI download failures, plus FCSC on 3.44.16.
Run qa/phase4c4/outages826b.py CACHE with PYTHONPATH pointing to each
source tree. Replaying the same local data with injected failures produced
68/3781 → 68/3745 → 67/3745 on A, and 71/3781 → 71/3745 → 71/3745 on B.
In order, these represent baseline, CAPMAS PDF and RBI blocked, then also
FCSC blocked. The last B run uses the UAE bundled 2023 table. This reproduces
the divergence by varying availability alone, not host software.

[First B CI](https://github.com/mhnd7-ai/Geomatics-Toolkit/actions/runs/52647049335)
failed health82.recovery on both hosts after the frozen checks passed.
A warm snapshot could bypass a subclass fetch policy. The new warm-primary
test failed before correction. The fast path now requires the original
fetch method. Custom policies retain full control of primary and alternate
routing. The original recovery assertions are unchanged.
