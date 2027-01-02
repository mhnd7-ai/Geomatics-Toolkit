# F8.2.7-A • School and hospital source discovery

In QGIS Processing open **Audit indicators for 195 countries** and enable **Discover school and hospital sources**. Add the HOT reports option to retrieve education and health maps (up to 390 reports). Both are optional. Use a new output directory. Offline mode requires cached inputs. See coverage.json for failed requests and source hashes. This audit does not replace the scheduled statistical ledger.

- [facility_leads.csv](facility_leads.csv) lists country–dataset pairs from four HDX title searches. The audit found 116 non-archived leads (36 education across 25 countries, 80 health across 58), 134 archived leads and 195 HOT education references. A country tag can include regional or thematic datasets. The declared source is catalogue metadata. Verify rights, scope, geography and coverage before use. The search is limited to the specified English title terms and rejects truncated results.
- [mapped.csv](mapped.csv) extracts educational fields from the 195 countries in countries.csv, with report hashes from the receipts. The unit is an OpenStreetMap feature tagged amenity=school, not a distinct active institution. A missing top tag stays blank. Snapshot dates vary. © OpenStreetMap contributors, ODbL, via HOT. Do not add other amenity types or combine these counts with enrolment or official totals.
- [government_schools.csv](government_schools.csv) contains 332 primary and secondary observations from the [Malaysian Ministry of Education](https://data.gov.my/data-catalogue/schools_district), CC BY 4.0. Latest year in the retrieved file, 2025. Filter Malaysia / All Districts for national values. State rows also use All Districts. Never sum across levels. Government only. The parser requires 16 states and independent reconciliation of district and state totals for each stage.
- [sources.json](sources.json) records retrieval evidence for the four catalogue queries and official CSV. Snapshot files document this run. The plugin fetches current sources independently.

Local checks on 2026-12-30 used real HDX, ministry and HOT downloads. The packaged QGIS 3.40.6 replay used the cached catalogues and ministry CSV and local copies of 195 HOT HTML reports. Direct network checks through the plugin cache also covered Egypt, Brazil and Australia. No inference from satellite imagery or change to hospital totals in this phase.

## الاستخدام

من أداة تغطية المؤشرات في 195 دولة فعّل اكتشاف مصادر المدارس والمستشفيات. فعّل تقارير الخرائط لقراءة عناصر التعليم والصحة. راجع تاريخ كل تقرير والمصادر المتعذرة. العناصر المرسومة قد تتكرر أو تنقص. لا تعتبرها حصرًا رسميًا. أرقام ماليزيا تخص المدارس الحكومية فقط. اختر مستوى إداريًا واحدًا عند الجمع.
