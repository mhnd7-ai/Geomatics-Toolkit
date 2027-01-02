# Hospital B · National hospital evidence

[195 decisions](review.csv) · [Source matrix](matrix/hospital_matrix.csv) · [JSON](matrix/hospital_matrix.json) · [Regional values](matrix/regional.json) · [Burundi reconciliation](reconciliation.json) · [Previous release of the matrix](../hospitalA/matrix)

The same 195 countries move from 88 to 98 populated records. There are 96 observations with a reference year and two inherited publication dates (Kiribati and Tuvalu). All 88 prior values, years and publishers were preserved. No hospital-only sample here establishes global comparability. The 150 target remains unmet.

## Added evidence

|Country|Count|Year|Publisher and statistical definition|
|---|---:|---:|---|
|[Burundi](countries/BDI.json)|149|2020|[Burundi INSBU](https://www.insbu.bi/documents/Annuaires/Annuaire_Statistique_Burundi_Edition_2023.pdf) — OFFICIAL_NATIONAL / INSBU 2023 Tables 4.03 and 4.04, last reconciled aggregate across 18 health provinces. Ownership splits disagree. Later totals quarantined.|
|[Eritrea](countries/ERI.json)|30|2023|[Eritrea national report to UN](https://documents.un.org/doc/undoc/gen/g24/030/88/pdf/g2403088.pdf) — OFFICIAL_NATIONAL / Para 16, December infrastructure. 30 hospitals + 54 health centres + 263 stations/clinics = 347 facilities.|
|[Micronesia, Federated States of](countries/FSM.json)|5|2011|[World Bank FSM PER](https://documents1.worldbank.org/curated/en/459201506345399463/pdf/107082-REVISED-FSM-PER-FINAL-19-11-17.pdf) — INTERNATIONAL_COMPILATION / PER para 156, national hospital count in 2011. Do not use the 2013 public-only table or 2014 narrative as the year.|
|[Equatorial Guinea](countries/GNQ.json)|18|2017|[Equatorial Guinea MPDE](https://mpde.gq/wp-content/uploads/2024/05/1.5-Camino-Recorrido-2008-2017.pdf) — OFFICIAL_NATIONAL / Camino Recorrido PDF p.98, Ministry and INEGE 2017. 2 regional, 5 provincial, 11 district. Other nonhospital facilities do not reconcile, excluded.|
|[Somalia](countries/SOM.json)|61|2020|[Somalia National Economic Council](https://nec.gov.so/wp-content/uploads/2023/04/GROWTH-AND-ECONOMIC-TRANSFORMATION-STRATEGY-GETS-FOR-SOMALIA-SOCIAL-SECTOR-EDUCATION-AND-HEALTH-FOR-WOMEN-AND-YOUTH-EMPOWERMENT.pdf) — OFFICIAL_NATIONAL / GETS social sector PDF p.58, March 2020. 11 public + 50 private. National scope as reported.|
|[Sao Tome and Principe](countries/STP.json)|2|2022|[São Tomé and Príncipe MOH](https://minsaude.st/wp-content/uploads/2023/08/Anuario-de-SAUDE-STP-2022.pdf) — OFFICIAL_NATIONAL / Ministry yearbook Table 13, operational hospitals 2015–2022. One referral and one regional. Health centres and posts excluded.|
|[Syrian Arab Republic](countries/SYR.json)|520|2019|[WHO EMRO Syria CCS](https://applications.emro.who.int/docs/9789292742003-eng.pdf) — INTERNATIONAL_COMPILATION / WHO CCS PDF p.19. All hospitals, 129 public across four ministries, remainder private. Reference year as reported, not today's capacity.|
|[Tanzania, United Republic of](countries/TZA.json)|676|2022|[Tanzania NBS PHC](https://www.nbs.go.tz/uploads/statistics/documents/sw-1720088450-2022%20PHC%20Initial%20Results%20-%20English.pdf) — OFFICIAL_NATIONAL / 2022 PHC Table 6 hospital column across 31 regions, mainland 662 plus Zanzibar 14. Community census, excludes dispensaries and health centres.|
|[Yemen](countries/YEM.json)|277|2024|[World Bank Yemen project](https://documents1.worldbank.org/curated/en/099112524175015864/pdf/BOSIB148e2ea8002719dfa10a07a55e303c.pdf) — INTERNATIONAL_COMPILATION / Project update PDF p.16, November 2024 hospital denominator for Yemen. 140 supported, excludes PHCs. Project universe, ownership coverage unspecified.|
|[Zambia](countries/ZMB.json)|212|2021|[Zambia Ministry of Health NHSP](https://www.moh.gov.zm/wp-admin/admin-ajax.php?action=wpfd&juwpfisadmin=false&task=file.download&wpfd_category_id=51&wpfd_file_id=7149) — OFFICIAL_DERIVED / NHSP revised Feb 2023 PDF p.30. December 2021, levels 4/3/2/1 plus mini hospitals (7+7+36+100+62). Excludes centres and posts. Standard levels alone 150.|

## Gaps, dates and quality

[97 remaining countries](gaps.md) · [Individual dossiers for all 195](countries)

- The ledger has 34 national and 64 international entries, including the two legacy snapshots. The review separates national observations from derived national figures, including Kenya and Zambia. No standalone licensing registry met the national completeness test for VERIFIED_REGISTRY. A directory does not confer that status.
- HISTORICAL identifies publication-only or historical directory evidence without a usable year for the series. PARTIAL indicates limited scope. CONFLICT refers to unresolved totals. UNAVAILABLE means no approved number in this search. A row can have a valid older observation and a newer conflict. Source type and freshness remain separate. At 30 December 2026, age 0–5 years is recent, 6–10 legacy and over 10 historical. Unconfirmed years remain undated. The oldest A entries (Sweden, Andorra, Bosnia and Herzegovina, Monaco, San Marino and Turkmenistan) remain unchanged. No comparable replacement was verified.
- Burundi Tables 4.03 and 4.04 show 149 in 2020 and the 18 individual province totals sum to 149. Ownership subcounts disagree. Do not use the ownership splits. In 2021, 2022 and 2023, sums of 175, 227 and 220 differ from published 176, 246 and 278. Later years are withheld. Compare [the actual rows](reconciliation.json).
- Tanzania Table 6 reports 676 hospitals across 31 regions, including Zanzibar. Region counts reproduce both subtotals. The population census community-services enumeration differs from a hospital licence census. Yemen is a World Bank project denominator, not a verified private/public register. Zambia includes 62 mini hospitals. Equatorial Guinea's hospital tiers agree but the separate nonhospital classifications differ by three.
- The conditional aggregation API needs an independently verified disjoint partition, a complete code set and matching definition, country and year. It cannot infer geographic exclusivity from a name. A duplicate, missing code, mixed year, invalid count or mismatching control total invalidates the sum.

## Research and verification

The dossiers contain 695 indexed queries, including local-language queries and archive searches across all 107 initial gaps. The date filter is a search hint only. Results can be unrelated, stale, or reindexed later. The URLs under leads are untrusted candidates. Only separately reviewed entries in the source matrix enter the engine. This is not a full registry audit of every agency in every language.

The bounded scanner requested 184 directory targets over HTTPS and selected sitemap checks. Across 254 requests, 99 returned HTTP 200. Other outcomes include redirects, 403, 404, 503 and transport failures. It never follows redirects or unreviewed extracted URLs. The parser ranks same-origin publication links from HTML, sitemap XML and public JSON indexes. No authentication or anti-bot workaround. Probe results are a snapshot before extending plural keyword matches. Re-running can change results.

Seven new rows have an additional PDF digest (BDI, ERI, FSM, SOM, STP, TZA and YEM). Other new entries rely on indexed publisher tables. All ten are reviewed transcriptions with row checksums. They are offline evidence, not automatic subscriptions. See survey_tools/hospital_national.py for explicit definitions and the 2015–22 São Tomé series. Records from the submitted online run and offline replay matched across all 195 countries for counts and years. A warm cache and bundled editions were used. The 161 regional rows cover nine countries. Tests for the six continents include administrative geometries, not full national registers in each region.

Run from the repository root with new output paths.

    python scripts/hospital_discovery.py probes.jsonl
    python scripts/hospital_audit.py state online
    python scripts/hospital_audit.py state offline --offline
    python scripts/hospital_review.py
    python -m unittest discover -v
    python scripts/build_plugin.py dist

The review script rebuilds the decisions from the frozen matrices, retaining the country research. CI runs the installed plugin checks through qa/phase4c4/frozen826b.py on both QGIS versions. Local Linux QGIS 3.40.6 verified 52 regional geometries in 26 countries including the 27 Egyptian governorates, Cairo 371 and Alexandria 137, as well as the new provincial controls.

## بالعربي

افتح ملف المراجعة واختار رمز الدولة من دليل الفجوات. كل ملف فيه عبارات البحث والروابط المرشحة وحالة المصادر وسبب القرار. الروابط المرشحة محتاجة مراجعة قبل الاستخدام. الإجمالي المسجل موجود في ٩٨ دولة، منها ٩٦ بس لها سنة رصد مؤكدة. ما تعتبرش السنة الأحدث أفضل لو التعريف اتغيّر أو الأرقام مش متطابقة. ما تجمعش أعداد الأسرّة أو العيادات مع المستشفيات، وما تعتبرش غياب الرقم صفر. الأرقام القديمة محفوظة، والمصادر المتعارضة موضحة منفصلة.
