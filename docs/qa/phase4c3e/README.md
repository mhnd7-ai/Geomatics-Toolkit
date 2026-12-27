# 4C.3-E · International acceptance / التحقق الدولي

Use the Thematic acceptance jobs for 34006 and 34416. Each runs the
extracted experimental ZIP with a clean profile. Set ACCEPTANCE_DIR to
an empty folder and run qa/phase4c2/host.py --world with the extracted
plugin on PYTHONPATH to retain evidence. Each job uploads ADM0 and ADM1
results.json, preview PNGs, QML and metadata for 14 maps per level.
Timings are single-run export measurements, not performance guarantees.
Temporary test layers are not distributed. Styles require matching fields.

The six Natural Earth countries are Egypt, Japan, Germany, Brazil, Mexico
and Australia. The six ADM1 codes are EG-SIN, JP-46, DE-SN, BR-RS, MX-SON
and AU-WA. Public-domain outlines are real. All rates and counts are
synthetic. The derived points are interior test anchors, not service locations.

Each level pairs six polygon fills with six graduated point maps on the
same observations. Check right-closed membership, ties at manual cuts,
matching breakpoints and counts, and two shared-scale proportional maps.
Reopen QML on fresh layers, inspect preview ink and verify input and
reported output checksums. The inspection does not certify every pixel
or printed layout. See also the 4C.3-D visibility and legend tests.

النتائج تشمل ١٤ خريطة للدول و١٤ للمناطق في كل إصدار. الحدود حقيقية
والأعداد والمعدلات تجريبية. النقاط داخل المناطق للاختبار فقط.
توجد الصور والأنماط وتقارير النتائج في مرفقات تشغيل الاختبارات.
اختبار جهاز المالك مؤجل لنهاية 4G.
