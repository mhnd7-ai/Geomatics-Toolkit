# F8.2.7-H · v1.10.1 Experimental

## استخدام الأداة

من أدوات المعالجة في QGIS اختر area_service_report وحدد طبقة حدود ومفتاحًا فريدًا وطبقات الخدمات. اختر نقطة من الخريطة أو أدخل الإحداثيات مع نظامها. اترك النقطة فارغة لإنشاء أطلس لكل المناطق. لإضافة إحصاءات رسمية اختر ملف matrix.csv ورمز الدولة والمستوى وطابق مفتاح المنطقة تمامًا. احفظ في مجلد جديد.

ملف services195.csv يجمع مشاهدات من سنوات مختلفة. الفراغ يعني غياب قيمة موثقة. مؤشرات الكهرباء والمياه والصرف نسب سكان. أعداد الطبقات تمثل المعالم المرسومة فقط وقد يظهر معلم حدودي في صفحتين. الجدولة اختيارية وتعمل أثناء فتح QGIS.

## Coverage and refresh

- services195.csv overlays the F snapshot with nonempty G/H observations from a limited cached replay. Older receipts remain in [F](../services827f/sources.json), additional receipts in sources.json. This is a composite, not a simultaneous live census. regions.csv contains selected regional rows, excluding the airport directory. Preserve year and reporting definition.
- 77 hospital counts (19 national, 58 international compilations), 118 gaps. Rwanda FY2023/24 derived from six hospital groups in Ministry of Health Fig. 25. Palestine 93 in 2022, not a current estimate. PCBS school total 3,190 in 2023 excludes Israeli authority schools. Five populated national schools fields. Bangladesh UGC registers separated by ownership, no inferred year.
- World Bank access indicators are percentages of population (194 electricity, 193 basic water, 193 basic sanitation). Bahrain registers and Qatar worship categories have specific scopes. Never add overlapping categories. wd_ is direct Wikidata class and country inventory only. OSM filters and mapped transport, industry and utility features cannot establish official totals.
- Run facility_counts with discovery for available feeds. Schedule refresh optionally while QGIS is open. refresh_priorities.csv flags age and missing values against 2026. Office links are leads, not automatic parsers. Network fallback and validated cached reuse cannot resolve missing publications. Reviewed national snapshots require review of new editions. Replaying identical scoped input twice produced 8,428 unchanged on second pass.

## QGIS reproducibility

Run surveytools:area_service_report with polygon layer, unique area key and up to eight vector layers. Optional point selects intersecting areas. With matrix.csv use exact ISO3, level and area identifiers. New output folder contains atlas.pdf and report.json. PDF shows a subset of observations. JSON retains all matches. WGS84 geodesic lengths after clipping. Shared boundaries may count twice.

atlas.json covers 11 areas including Lord Howe separately with Natural Earth 1:10m major roads and railroads plus scheduled small, medium and large OurAirports records. alexandria.json uses 29.92 E, 31.2 N and the CAPMAS hospital row from coverage826b. CI uses ten simplified Natural Earth polygons and synthetic service geometries for deterministic clipping checks. No Windows Desktop claim.

Inputs from https://naturalearth.s3.amazonaws.com/10m_cultural/ and https://ourairports.com/data/

    efc59726337323058f9446210adc96673179cd344e053666ee3d28cb58ba2b05  ne_10m_admin_1_states_provinces.zip
    880b235383a1e1ccf33f4ea6f82b6755a2ffbce07e3974e412b43e88fe954ae9  ne_10m_roads.zip
    0bce64d1bb7ce1178810f0a341322b0459acb0689a61016259ef38f75abed0a4  ne_10m_railroads.zip
    23576b3d9fd9b5de36615d2e9f59ffeeeadf98846a4f3a6327134a654c9c391f  airports.csv
    6f783154777ef36276c2e319484b5f4815540b63fbf7bd64a2582e0e45918d65  dist/survey_tools-1.10.1.zip
