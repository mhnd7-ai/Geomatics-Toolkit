# Hospital A · National coverage and evidence

[195 countries, CSV](matrix/hospital_matrix.csv) · [JSON](matrix/hospital_matrix.json) · [107 gaps](matrix/gaps.csv) · [regional records](matrix/regional.json) · [facets](matrix/categories.json) · [receipts](matrix/run.json) · [endpoint checks](probes.csv)

The [previous ledger](../hospitals827/hospitals.csv) contained 84 populated rows and 111 gaps. The same measure now gives 88 and 107. Of the 88, 27 carry the national statistics source label and 61 are international compilations. Definitions and dates vary. Only 86 have an observation year under this audit's rule. Kiribati and Tuvalu retain their legacy publication years for compatibility and have a distinct status. Do not use those two years as observation dates.

| Addition | Count | Year | Basis and checks |
|---|---:|---:|---|
| Cuba |150|2022|PAHO country strategy p.20. Excludes polyclinics and beds.|
| Kenya |912|2022|Master Facility List in HLMA Table 2. Derived from distinct KEPH hospital levels 4–6 (884 + 23 + 5). Their ownership rows reconcile. The all-facility ownership footer differs by five and was excluded.|
| Vanuatu |6|2016|World Bank assessment Fig 4-2, Ministry database. One per province including Torba mini-hospital.|
| Zimbabwe |223|2022|Ministry DHIS2, WHO AFRO HLMA Table 4. Ten provinces, excludes 1,644 clinics. Indexed table transcription with a row digest. Direct PDF retrieval failed.|

Barbados (7, publication September 2011) and Marshall Islands (2, publication May 2020) lack explicit observation years. Another 23 gaps have only PAHO historical directory evidence (Table 10, 1996–97). Registration completeness is unknown. These groups and 82 countries without a count remain gaps. Blank means unknown. The target above 100 was not reached.

Use the status, source, definition, retrieval date and SHA-256 together. The definition identifies transcription hashes. Six fixed PDF editions use file hashes and manually reviewed tables. Changed files require re-verification. Directory and snapshot fields never overwrite accepted observations. Administrative coverage is partial, especially Saudi Arabia (two rows). In Egypt the 27 rows sum to 1,830 in 2024 including Cairo 371 and Alexandria 137.

Government, private, university, military, specialized and charitable are independent facets. Never add them. Faith-based remains separate. University, military and charitable mappings have fixture coverage only. Facility points, health centres, beds and hospital densities are excluded. Pakistan public counts, Ethiopia public hospitals and mixed Malaysian private institutions do not resolve all-sector gaps.

## Reproduce from the repository root

    python -m unittest discover -v
    python scripts/hospital_audit.py state online
    python scripts/hospital_audit.py state replay --offline
    python -m qa.phase4c4.hospital_live oecd-cache
    python -m qa.phase4c4.hospital_probes fresh-probes.csv
    python scripts/build_plugin.py dist

Use new export paths. The committed matrix is a replay with a populated cache. A clean offline installation cannot re-download the source files. A network-enabled refresh with a warm cache and its offline replay matched all 195 ledger values and years. The [separate OECD cold retrieval](oecd-replay.txt) and offline read matched 1,612 country-year candidates across 48 codes. Review is required before promotion.

The bounded readers in survey_tools/hospital_tables.py require explicit field, unit, category and scope mappings and approved URLs. Tested with SDMX-CSV online and controlled REST JSON, CSV, JSON, XML, SDMX, XLSX, GeoJSON, ArcGIS REST attributes, WFS and CKAN payloads. These are finite table readers, not automatic pagination or approval of arbitrary portals. Discovery checks cover 20 endpoints. HTTP 200 alone cannot establish eligibility. HDX metadata, GHO catalogues and the World Bank and Eurostat bed indicators do not provide a new comparable count. ASEANstats returned 202, GCC-Stat 404 and DHIS2 demo 302. See probes.csv for individual results.

## دليل الاستخدام

افتح ملف المصفوفة واختار الدولة، وراجع سنة الرصد والتعريف والمصدر قبل المقارنة. فيه ٨٨ دولة في السجل بنفس معيار المرحلة السابقة، منها ٨٦ بس لها سنة رصد محددة. سنة كيريباتي وتوفالو تخص النشر. بيانات باربادوس وجزر مارشال منفصلة، ودليل البلدان الأمريكية التاريخي مش بديل عن الحصر الوطني. الخانة الفاضية معناها إن الرقم غير متاح.

ما تجمعش فئات الملكية مع التخصص أو التبعية الجامعية والعسكرية والخيرية لأن نفس المستشفى ممكن يدخل في أكتر من فئة. استخدم أمر التحديث الأول مع الإنترنت وبعده أمر إعادة القراءة من نفس المخزن للعمل بدون اتصال. راجع حالة المصدر والبصمة قبل استخدام الأرقام.
