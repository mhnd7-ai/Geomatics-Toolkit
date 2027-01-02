# F8.2.7-B • Facility counts and scheduled refresh

## التشغيل

في «حالة المصادر» افتح «حداثة البيانات»، واختَر «حصر المنشآت» ثم البلد المطلوب أو كل البلدان. فعّل «جدولة الاختيار فقط» واختر يوميًا أو أسبوعيًا أو كل 30 يومًا. يتبع الجدول الاختيار الحالي ويحفظه عند إعادة فتح البرنامج. راجع النطاق بجانب موعد الفحص. يتطلب التحديث فتح QGIS واتصالًا بالشبكة عند التنزيل. خرائط التعليم لها اختيار منفصل باسم mapped education.

من أداة تغطية المؤشرات في 195 دولة فعّل خيار اكتشاف وحصر المنشآت للحصول على ملف الأعداد. افصل المدارس حسب المرحلة والقطاع والمستوى الإداري. سجلات المواقع الصحية والتعليمية قد تتكرر أو تنقص.

## Operation

Open Source health → Data freshness. Choose **Facility counts** for the nine countries below or select an individual series. Choose **Schedule selected scope only** to follow the current country and indicator filters on the daily, weekly or 30-day schedule. Changing the selection reschedules the check. Leaving that box unchecked schedules all statistical sources. Scheduling is off by default and needs a running QGIS session. A check may reuse unexpired files. Update selection requests a manual refresh. Offline mode suppresses scheduled jobs. A failed scheduled run retries after one hour.

Choose **mapped education** separately for HOT summaries (up to 195 downloads if no country is selected). These OpenStreetMap counts carry snapshot dates and remain outside official school series. Missing top tags stay unknown. The Processing 195-country audit adds the facility CSV with DISCOVERY enabled. REPORTS also enables map downloads. Schedule updates the local SQLite ledger. Run the audit again for fresh exports.

## Evidence and limits

[650 observations](facility_counts.csv) across 9 countries, including 610 subnational rows across 220 area labels. [20 input receipts](sources.json) include metadata and datasets. Each series has a distinct scope. Do not sum administrative levels, stage counts or sectors and totals together.

- Philippine Statistics Authority PXWeb tables 9.18 and 10.10. GET dimensions and POST an empty query with JSON response to the same endpoint. Five years per table checked against sector splits and 17 regional sums. 2024 regulated hospitals 1,312 (456 government and 856 private). School year 2023–24 uses the ending year. Elementary 49,310, junior high 16,343, senior high 12,767. Institutions may span levels. 60 national history cells are stored on grouped ledger refresh.
- South Africa Department of Basic Education, School Realities 2024 table 2. Ordinary schools only. Nine provincial sums match 22,381 public and 2,469 independent. The reviewed PDF digest is required, changed editions require review.
- Malaysia Ministry of Education (CC BY 4.0). Government primary and secondary counts for 2025, separately reconciled by district, state and nation.
- Giga via HDX for Brazil, Djibouti, Honduras, Mexico, South Africa and Sri Lanka. 459,339 rows. 16,745 repeat occurrences of normalized name and exact coordinate keys. Matching keys cannot establish identities. Brazil CC BY-SA, other five CC BY. Only aggregates are exported.
- Ethiopian Ministry of Health via 3iS on HDX, CC BY. 40,525 distinct register IDs, 471 approved and two pending hospital records. Status does not establish operation or completeness. Counts follow the supplied 13 area codes. Absent categories are omitted.
- HDX source period and resource revision are preserved separately from observation year. Fixed resource IDs, expected provider, geography, size and schema gate imports. A replaced resource URL needs review. Scheduled checks do not discover all future publications automatically.

Local packaged QGIS 3.40.6 checked a real background job with populated cache, offline Processing exports and three cached education summaries (Egypt, Australia, Brazil). A second ledger run left 650 rows unchanged. The CI scheduling test uses a simulated task result to check filter persistence and duplicate suppression. No multi-day outage or native Windows QGIS test.
