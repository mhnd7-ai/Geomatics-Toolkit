# Hospitals only · PR 49

حصر المستشفيات في 195 دولة. يحتفظ التقرير بالسنوات التاريخية، والفراغ يعني أن الإجمالي الوطني ما زال غير متاح. روابط المكاتب الإحصائية في ملف الفجوات نقاط بداية للبحث. شغّل الأمر التالي من جذر المشروع وحدد مجلد نتائج جديدًا في كل مرة.

Run from the repository root with Python 3.10+ and project dependencies, even when QGIS is closed.

```
python scripts/hospital_audit.py state/hospitals reports/first
python scripts/hospital_audit.py state/hospitals reports/replay --offline
```

Reuse the state directory. Each run exports the latest accepted national hospital observations, a missing-country list and a run log. The command does not install a schedule. A caller can invoke it from a scheduler with a unique output folder. A country office URL is a research lead. Only source_url identifies count evidence.

The checked-in example is a cold offline replay over the H baseline. Its 24 unavailable requests are expected without a cache. It covers 84 countries (25 national, 59 international), including eight observations before 2021. 111 remain missing. It is not a live census. Source definitions differ. OSM features, beds, clinics and partial territories do not fill these gaps.

| Source | Year | Hospitals | Method |
|---|---:|---:|---|
| Brazil ANS / CNES | 2026 | 6,610 | June general + specialized establishments, all payers. Table 11, excludes standalone emergency units. |
| Singapore MOH | 2025 | 31 | Acute + psychiatric + community. Ownership sums checked separately. |
| Panama INEC | 2025 | 62 | Table 1, 2021–25 checked against all facilities minus non-hospital groups. |
| Liechtenstein AS | 2024 | 3 | 2026 yearbook p.277, hospitals only. |
| Uganda MOH | 2018 | 181 | Historical master list p.15. Four hospital columns match regional sums. Other facility counts vary across summaries. |
| Kiribati KDP | 2025 | 4 | Four named hospitals, publication snapshot. |
| Tuvalu World Bank | 2025 | 1 | Sole hospital in country description, publication snapshot. |

Brazil and Singapore use web table readers with reviewed fallback rows. The Brazil reader targets the June 2026 table. Singapore accepts consecutive rolling columns. A revised known value or changed layout requires review. The five other additions are reviewed transcriptions. Snapshot digests cover the encoded data. Freshness of the publication is distinct from retrieval time.
