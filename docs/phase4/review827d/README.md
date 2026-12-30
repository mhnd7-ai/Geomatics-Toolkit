# Phase 4C.4-F8.2.7-D · Experimental

من صندوق المعالجة اختر «تصنيف المنشآت ومطابقة المصادر». أدخل طبقات نقاط لها معرّف فريد بين جميع المصادر واسم وجهة، أو اختر التنزيل برمز الدولة. احتفظ بالأصول وراجع الاقتراحات قبل استخدامها. يشمل تقرير المراجعة سجلات ومواقع، فاحتفظ به محليًا. الاقتراحات وكثافة المستشفيات ونسب الخدمات المدرسية لا تُضاف لأعداد المنشآت الرسمية.

## Processing and automation

Use `surveytools:facility_review` in Batch Processing or Model Designer. Example in QGIS Python with a fresh destination per run

```python
import processing
result = processing.run("surveytools:facility_review", {
    "MODE": 3, "ISO": "DJI", "OFFLINE": False,
    "OUTPUT": "/tmp/dji-review-01"
})
```

- MODE 0 accepts POINTS, a list of layers such as Health Access Atlas outputs. Other modes can also append local layers. Supply single points with CRS, globally unique uid, provider, name and optional category, address, postcode. Use one country per run. Names up to 250 characters. Input fields outside this schema and Z/M dimensions are omitted. Outputs are WGS84.
- MODE 1 requests health catalogues. MODE 2 requests HOT education. MODE 3 pairs OSM with HDX Giga school inventories for DJI, LKA, ZAF, HND, MEX, BRA or selected Approved ETH facilities. Routes depend on availability, metadata and volume. Giga IDs are edition/row references. Large inventories can exceed the 100,000-point budget. Split local layers with overlapping search margins and reconcile edges separately. Inspect failures, skipped locations, stale flags and source licenses. OFFLINE replays cache. Online requests use the country code. The model runs locally.
- Feed SITES into the satellite check within its 50,000-point limit. JSON lists reversible merge evidence and review pairs. Identical IDs must agree. Cross-provider merges require a unique reciprocal same-type match within 20 m and matching non-generic names after case and space normalization. Known address/postcode disagreements block merging. OSM yields to other sources, then UID breaks ties. Nearby similar names within 100 m can enter review. A merge is provisional. No audited real-world duplicate labels were available.
- The local classifier fits distinct unambiguous normalized names in this batch. Each eligible class needs three examples and at least two eligible classes are required. Word and character trigram cosine similarity must reach 0.32 with a 0.15 lead. Scores are uncalibrated. Category stays unknown for suggestions and abstentions. Declared types alone are used for matching. Images do not establish a site's function.

## Evidence

Run qa/phase4c4/evaluate827d.py with QGIS Processing and the packaged provider initialized. evaluation.json contains aggregate results only. Within each country the test split groups retained named records by SHA-256 of normalized name modulo five equal to zero. A separate Amhara (ET03) test excludes all matching normalized names from training. Agreement measures consistency with existing labels, affected by language and class imbalance. Results do not validate national completeness. Credits include OpenStreetMap contributors (ODbL) via HOT and the HDX publishers in the receipts. Respect each source license when redistributing derived data.

coverage195.csv shows latest available observations per country for three additional scheduled statistics, with missing cells left empty. See sources.json for retrieval dates and digests. WHO DEVICES00 is historical density per 100,000, including public-only series. UIS SCHBSP.1.WELEC and SCHBSP.1.WINTERN cover primary school access to electricity and internet for pedagogical purposes. The UIS query starts in 2008. Values carrying magnitude flags are excluded. Refresh works through the existing optional scheduler in an open QGIS session. Facility matching runs on demand or as a model step.
