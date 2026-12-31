# Hospital D · تجريبي | Experimental 1.10.1

[Dashboard HTML](report/index.html) · [Map](report/coverage.png) · [PDF](report/hospital.pdf) · [Excel](report/hospital.xlsx) · [CSV](report/hospital.csv) · [JSON and receipts](report/hospital.json) · [GeoPackage](report/hospitals.gpkg) · [QML](report/hospitals.qml) · [Country audit](audit.csv) · [Counts](audit.json)

Download the HTML and open locally. Zoom the map in your browser or click a label point to find the corresponding row. Search by ISO3, English or Arabic. White means no accepted value. Gold means publication date only or more than five calendar years old. The dots are Natural Earth labels, never hospital coordinates. Load the GeoPackage with its sibling QML in QGIS for an editable thematic coverage layer.

نزّل ملف HTML وافتحه محليًا. ابحث بالعربي أو الإنجليزي أو بكود الدولة. النقاط لعرض الدول فقط، وليست مواقع مستشفيات. الأبيض يعني غياب رقم مقبول، والذهبي يعني مرور أكثر من خمس سنوات أو توفر تاريخ النشر فقط. من أدوات المعالجة في QGIS اختر «لوحة بيانات المستشفيات والتحديث»، وحدد ملف hospital_matrix.json من [مجلد المرحلة السابقة](../hospitalC/matrix) مع الملفين regional.json وcategories.json بجانبه. اختر مجلد حالة خاص ومجلد إخراج جديد. الوضع المحلي لا يتصل بالإنترنت. التحديث اليدوي أو المستحق يعمل في الخلفية عند تشغيله من صندوق المعالجة. كود الدولة يقيد الفحص، والتقرير يظل عالميًا. لا تجمع التصنيفات المتداخلة. راجع شروط الناشر قبل إعادة توزيع البيانات.

## Run from the repository

Use Python 3.10 or 3.12 with the project's locked runtime and Poppler tools for PDF routes. Keep all three C reference JSON files together. The plugin ZIP contains the code and display geometry, not the research tree. Processing → Hospital data dashboard and refresh uses the same inputs and a writable private state folder. Use a new report directory. The offline Processing mode reads the ledger directly. The CLI also checks locally available connectors. Add `--spatial` in a configured QGIS Python shell for PDF, PNG, GeoPackage and QML. Ordinary Python writes HTML, JSON, CSV and XLSX.

```sh
python scripts/hospital_refresh.py ./private-state
python scripts/hospital_refresh.py ./private-state --online --country EGY
python scripts/hospital_refresh.py ./private-state --online --resume --due --interval weekly --policy docs/phase4/hospitalD/policy.json
python scripts/hospital_refresh.py ./private-state --online --country EGY --discover
```

No schedule is installed. Omit country for all approved routes. Manual checks ignore the due date. Due mode uses elapsed days since the last successful online check for the same publisher and scope (daily 1, weekly 7, monthly 30). A successful check does not imply approval of a new observation. Reuse the same flags with --resume after interruption. Each invocation produces a separate report. Inspect the failures array even on process success. Keep state outside public repositories. Archive or remove old report folders independently of the SQLite file and cache.

التشغيل المجدول اختياري ومستقل عن فتح QGIS. استخدم نفس مسار الحالة ونفس الخيارات لاستئناف العمل. اضبط [السياسة](policy.json) لكل مصدر بيوم أو أسبوع أو ٣٠ يومًا. احذف سطر كرون أو عطّل مهمة ويندوز لإيقاف الجدولة. لا تُفعّل جدولة GitHub قبل وجود الملف في الفرع الافتراضي. أي روابط جديدة للمراجعة فقط.

Examples with fixed local paths, under a non-administrator account. Add only the cron line to crontab and remove that line to stop. In Windows use Task Scheduler or the following commands in cmd.exe with paths adjusted. The machine must be running. The daily trigger applies each publisher's individual due policy.

```text
37 4 * * * /opt/geom/venv/bin/python /opt/geom/scripts/hospital_refresh.py /var/lib/hospital --online --due --resume --policy /opt/geom/docs/phase4/hospitalD/policy.json

schtasks /Create /TN HospitalAudit /SC DAILY /ST 04:37 /TR "C:\Geom\venv\Scripts\python.exe C:\Geom\scripts\hospital_refresh.py C:\HospitalState --online --due --resume --policy C:\Geom\docs\phase4\hospitalD\policy.json"
schtasks /Change /TN HospitalAudit /DISABLE
schtasks /Change /TN HospitalAudit /ENABLE
```

[GitHub workflow](../../../.github/workflows/hospital-refresh.yml) is read-only, never commits and only summarizes counts. Manual dispatch requires registration on the default branch. Scheduled execution requires the workflow there and HOSPITAL_SCHEDULE set to enabled. Remove the variable to disable. Cache retention is best effort. Never use the Actions cache for private records, tokens or an authoritative backup. Only enable for sources whose terms permit caching in the repository. No scheduled run or OS task installation was performed.

## Audit of 195 countries

[Before A](../hospitals827/hospitals.csv) 84 → [A](../hospitalA/README.md) 88 → [B](../hospitalB/README.md) 98 → [C](../hospitalC/README.md) 100 → D 100. All previously populated values and years checked. No new country qualified. Under the existing review taxonomy 31 national and 4 derived from national sources, 63 international, two with only publication periods (KIR, TUV). Zero registries independently certified complete here. The 15 dated values older than five years are flagged separately. For the 95 gaps the B dossiers distinguish 28 partial, 3 conflicting (IND, GMB, MDG), 40 unavailable and 24 directory or publication-only leads. Thus the HISTORICAL decision spans 26 countries, not 26 usable annual counts. Country-specific reasons and links are in audit.csv. The 190 national office references and five contextual links are research leads, not additional connectors.

التغطية ١٠٠ قيمة من ١٩٥ تشمل رقمين بتاريخ نشر فقط. لا يوجد ما يثبت اكتمال سجل وطني لكل منشأة. ٩٥ دولة بلا رقم معتمد. لم يتم تحويل عيادات أو أسرّة أو تقديرات أو نقاط خرائط إلى إجماليات رسمية. راجع ملف التدقيق لكل دولة، ومصادر البيانات وأسباب المراجعة داخل التقرير.

A global run and a due retry checked 51 logical routes. Of 29 online successes, 24 supplied national rows and five supplied contextual information only. 21 routes used bundled evidence only. 21 online routes matched at least one eligible national observation. Automation is the number of distinct countries with a validated live match divided by the target universe, 70/195 (35.9%), or 70/100 of populated rows. This measures revalidation, not discovery of newer years. The due retry skipped 29, checked 22 and did not restore GASTAT. Saudi Arabia returned an HTML rejection instead of a PDF (HTTP 200 on direct check). The 2024 value of 516 remains pinned, without a fresh verification badge. [Egypt discovery](discovery.json) returned identical content at the index and sitemap, no qualified links. The 65 review events include repeated failure diagnostics, alternate definitions and older editions, not 65 distinct country failures.

161 administrative observations for nine countries include all 27 Egyptian governorates (1,830 in 2024 including Alexandria 137 and Cairo 371). Saudi evidence covers two regions only. [Seven city probes](cities.json) cover six continents. These count distinct mapped IDs within 10 km of Natural Earth reference points, not municipal totals or deduplicated legal entities. © OpenStreetMap contributors, [ODbL](https://www.openstreetmap.org/copyright). Natural Earth display data is public domain. Retain publisher citations. No blanket clearance for redistribution of source tables or generated reports is implied.

## Integrity and recovery

SHA-256 pins anchor the baseline. Existing geo_store enforces HTTPS allowlists, conditional validators, bounded retries with jitter, circuit state, integrity checks, interrupted transfers where supported and atomic promotion. An exclusive OS lock protects each state directory. A SQLite transaction commits the edition, area rows, anomalies and remaining work together per publisher. Report publication uses a staged directory. A killed transaction rolls back. Back up the private state while idle. SQLite quick_check detects structural damage but does not reconstruct a lost disk or authenticate user edits.

Review is mandatory for new authorities, previously unsupported scopes, large changes over 35%, older years, revised values in the same year, changed administrative keys, duplicate observations, incompatible sectors and unexplained totals. Only known closed partitions are summed. The existing Hospital C entity resolver handles raw facility identities separately. Aggregate tables cannot prove facility uniqueness or detect boundary moves with unchanged codes. No new source becomes trusted from a discovery result. Rejected documents are inspected as inert bounded text for candidate column positions and same-origin links only. This is not an OS sandbox. --discover checks reviewed public office indexes at most weekly and never promotes the links. Alternative evidence stays separate. Resolving review entries requires an independently reviewed adapter or baseline change. No background code generation or silent overwrite.

## Reproduction

Run from the repository with PYTHONPATH=. for QA scripts. Run python -m unittest discover -v, python qa/phase4c4/hospital_d_audit.py and python qa/phase4c4/hospital_d_bench.py. [Timings](performance.json) compare three fresh offline states before and after skipping irrelevant country/indicator expansion within D. They exclude startup, network and QGIS. Run qa/phase4c4/frozen826b.py with the extracted plugin first on PYTHONPATH, QGIS Processing available and a headless display. For the city probe place the HOT archives from cities.json under ISO3.zip alongside Natural Earth 10m populated places simple as cities.zip and pass that folder to qa/phase4c4/hospital_d_cities.py. Live results can change.

[Local evidence](local.txt) distinguishes live, offline and injected failures. The online captures predate the final optimization. Replaying all 29 successful routes from cached bodies with the original receipts against the tightened checks preserved the verified sets. Test fault injection is not proof of live provider recovery. See PR checks for separate environments. Physical owner acceptance remains deferred to Phase 4G.
