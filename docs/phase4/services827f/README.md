# Phase 4C.4-F8.2.7-F · Services in 195 countries

في QGIS افتح أداة «تغطية المؤشرات في 195 دولة» وفعّل حصر الخدمات. ابحث باسم الدولة أو رمزها في [الجدول](services195.csv)، وافتح [التفاصيل المحلية](service_regions.csv) للمحافظات والمناطق المتاحة. الخانة الفاضية معناها إن الرقم غير متاح. راجع السنة والقطاع قبل المقارنة. أعمدة wd_ بتعد سجلات ويكي بيانات، وأعمدة registry_ بتعد سجلات الجهات الحكومية. ما تجمعش أرقام المصادر المختلفة مع بعض.

Use Processing → Audit indicators for 195 countries → include services. The optional discovery pass adds network requests. The full scheduled refresh and the facility_counts refresh use the same service inventory. Existing opt-in scheduling requires a running QGIS session. A country filter limits output and targeted feeds. Shared aggregate requests still cover the world. A partial JSON refresh has its own filename to preserve the last complete report. Check the ledger for accepted revisions and the review queue before publishing.

## Evidence from the facility refresh

The checked-in tables were regenerated offline on 2026-12-30 after live retrieval. [Receipts](sources.json) identify URLs, extraction details, retrieval times and digests. For manually transcribed tables the locator explicitly identifies a hash of the transcribed data. [Availability](availability.json) lists three missing cached documents. Reviewed, pinned tables preserve Indonesia and UAE hospital totals and the earlier Jordan edition. Vietnam uses a government report on the national health conference, with an October 2024 cut-off. Its parser rejects changed totals. Jordan 2025 replaces 2024 for current reporting. [History](series.csv) contains 3,406 source observations from series-enabled routes, including superseded years. Standalone snapshots and registry rows are outside this series.

| Measure | Evidence available | Interpretation |
|---|---|---|
| Hospitals | 73 countries, including 15 direct national sources and 58 international compilations | 122 gaps. Definitions and years vary. |
| Schools | Jordan and Singapore totals, US NCES estimate | US elementary and secondary schools include rounded private estimates. France has 62,375 unique school identifiers across 18 regions. Philippines and Qatar tables by level can count the same campus more than once. |
| Universities | Jordan public and private, Pakistan and Malaysia public, India UGC categories | India central, state, private and deemed categories do not imply a two-way ownership split. Bahrain lists locations. |
| Culture | Türkiye national museum and archaeological totals, India ASI subsets | Heritage properties, protected monuments, archaeological sites and museums have distinct scopes. |
| UNESCO | 1,273 distinct properties across the source list, 173 target countries represented | Transboundary properties contribute once per state. Property 148 has no assigned country code. |

Wikidata counts distinct direct P31 records by P17. Hospital, school, university, museum and archaeological queries return records for 190, 183, 190, 182 and 161 target countries respectively. Public and private university tags occur in 145 and 123 countries. Coverage is incomplete and includes historical entities. Pakistan has one dual tag. Never sum those columns. No year is inferred from a download date. [Review cases](service_review.csv) also include the Jordan series break, a Bahrain registry difference and Qatar 2018/19. The latter fails reconciliation and stays outside accepted history.

## Validation and limits

- [448 regional observations](service_regions.csv) span seven countries. The packaged host checks a national subtotal in each against its constituent areas. The full matrix also contains other administrative datasets.
- Qatar discovery checks the publisher, identifiers, schema and record count before using a changed endpoint. School totals must agree across eight municipalities by stage and sector. Unrecognised layouts require review. PDF extraction supports specific Malaysian and Pakistani tables with a verified-edition fallback. US Excel parsing is pinned to a reviewed workbook. These parsers do not generalize to 195 governments.
- The [Bahrain exercise](bahrain.json) ran government and HOT health and education points through review mode 4 and ESA WorldCover 2021. All 765 source identifiers survived online and offline, with 24 candidate pairs and zero automatic merges. Land cover cannot establish the institution type or prove that two records refer to the same site.
- Source category, release date, sector consistency, administrative reconciliation and prior revisions govern decisions. No community record substitutes for a national count. Different scopes remain separate. Check source licences before redistribution. Map data © OpenStreetMap contributors, ODbL. Wikidata CC0. WorldCover attribution is included in the exercise report.

When both Egyptian catalogue requests fail with a temporary search error, census discovery checks the UN Statistics Division calendar. It ignores planned and unconfirmed entries, retains CAPMAS diagnostics, and reports an independent calendar match only for the selected year. A newer calendar signal requires review. This fallback supplies no population figures or health counts.
