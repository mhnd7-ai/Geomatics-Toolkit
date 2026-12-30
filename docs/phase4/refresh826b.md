# Statistical refresh · تحديث الإحصاءات

In **Source health → Data freshness**, choose a country and/or indicator and
**Update selection**. **Update all** checks statistical routes. Select
**mapped** separately for HOT reports (up to 195 reports). Turn on **Offline**
to use validated local inputs only. Cancel to stop before the next commit.
Scheduled checks are off by default. Enable daily, weekly or 30-day checks
in this QGIS profile. Due checks run in a background task at startup and
while QGIS is open. A scheduled source failure brings the next check forward
to one hour. No external scheduler or account is installed.

من **حالة المصادر ← حداثة البيانات** اختار الدولة أو المؤشر واضغط **تحديث المحدد**.
زر **تحديث الكل** بيراجع الإحصاءات. لو محتاج بيانات الخريطة اختار **mapped**
لوحده، وممكن يطلب لحد ١٩٥ تقرير. **بلا اتصال** بيستخدم الملفات المحلية المتحقّق
منها. الجدولة مقفولة افتراضيًا. تقدر تختار كل يوم أو أسبوع أو ٣٠ يوم. لازم
QGIS يكون مفتوح، ولو ميعاد الفحص فات، هيتراجع وقت التشغيل. لو فشل مصدر في
الفحص المجدول، المحاولة الجاية بعد ساعة. إلغاء المهمة بيوقفها قبل اعتماد
الدفعة لو لسه ما اتسجلتش.

Age uses observation years. Recent is 0–5 years, legacy 6–10, historical
over 10. Undated is unknown. A successful local check is not a publication
date. Latest verified refers to accepted local evidence. A review row is
a candidate, not permission to publish. A blank is never zero.

العمر بيتحسب من سنة الرصد. لحد ٥ سنين حديث، من ٦ لـ١٠ قديم، أكتر من ١٠ تاريخي.
تاريخ الفحص مش تاريخ نشر، وآخر سنة معتمدة تخص البيانات المتاحة محليًا.
السجلات قيد المراجعة ما ينفعش تستخدمها كأرقام مؤكدة. الخانة الفاضية مش صفر.

## Developer notes

- Call survey_tools.coverage_refresh.update with a profile ledger folder,
  cache path and a cancellation check that raises. Optional country is ISO3,
  metric is a member of INDICATORS. Scheduled TTL defaults to seven days or
  30 for health PDFs, WPP and ZIP. Override via intervals keyed by hostname
  in days. Manual checks revalidate eligible unpinned files. ETag and
  Last-Modified are used where supplied. Validators do not replace checksums.
- Writers use the existing process lock and recoverable file replacement.
  A statistics reader pins an immutable file by link or private copy, verifies
  its digest against metadata, then parses it. A miss, mismatch or necessary
  refresh takes the serialized path. A busy writer can still delay a miss.
- SQLite publishes current, revisions, historical series and run state in one
  transaction. A failed transaction leaves the previous observations intact.
  Downloaded files commit independently. Raw history includes competing series.
  Existing Processing exports still collect directly. They do not constitute
  manual approval of a quarantined ledger revision.
- Source or category changes, older replacements, same-year value changes,
  jumps above 35%, stale or unreconciled observations require review.
  This heuristic does not establish definition equivalence or boundary vintage.
  There is no one-click approval. Check publication definitions and local
  geography before reuse. Discovery is restricted to known publisher schemas.
  Changed PDF editions require new verification and a new digest.
- See the [audit](../qa/phase4c4f826b/README.md), [gaps](coverage826b/gaps.csv),
  [matrix](coverage826b/matrix.csv), [JSON](coverage826b/matrix.json.gz),
  [observation years](coverage826b/years.csv), [series](coverage826b/series.csv)
  and [receipts](coverage826b/sources.json). Source terms still apply.
