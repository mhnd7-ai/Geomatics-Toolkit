# F8.2.7-C • Facility satellite evidence and official data

## طريقة الاستخدام

من صندوق المعالجة في QGIS اختَر فحص مواقع المنشآت ببيانات الأقمار الصناعية. استخدم طبقة نقاط المدارس أو المستشفيات، ومنها ملف مواقع أطلس الصحة. الوضع الافتراضي يستخدم ESA WorldCover لسنة 2021. لاختيار Google Earth Engine ثبّت earthengine-api في بيئة بايثون الخاصة بالبرنامج وسجّل الدخول بأداة الاتصال الموجودة ثم أدخل معرّف مشروع Google Cloud المسجّل. أوضاع Google ترسل الإحداثيات وفهارس مؤقتة إلى Google عند الاتصال. وضع العمل دون إنترنت يستخدم الملفات المحفوظة فقط.

الملف screened.geojson يربط النتائج بمعرّف النقطة الأصلية. راجع evidence.json لمعرفة مصدر البيانات والدفعات المتعذرة. الفرق بين السنتين يخص احتمال وجود عمران، ولا يثبت افتتاح مدرسة أو إغلاق مستشفى. لا تُستخدم هذه النتائج في تعديل الإحصاءات الرسمية.

## Operation

Use Processing → Global atlas data → Check facility points with satellite data (surveytools:facility_satellite). The algorithm accepts 1–50,000 single points with a valid CRS, including the health atlas sites.geojson. Use a new output folder. Join source_fid against the original feature ID before editing or reordering the input. No input attribute names or values are forwarded to Google. Locations are sensitive. Only use Earth Engine modes with permission to transmit the coordinates. Output GeoJSON retains the coordinates locally.

| Mode | Evidence |
| --- | --- |
| 0 (default) | ESA WorldCover 2021 v200 10 m class at the point, 50 means built-up |
| 1 | Google/WRI Dynamic World V1, mean Sentinel-2 derived built probability for two consecutive completed calendar years |
| 2 | Dynamic World where the target year passes the observation threshold. Otherwise try WorldCover 2021 within the tile budget |

Install earthengine-api in the QGIS Python environment for online modes 1 and 2. Use the existing Earth Engine sign-in tool and a registered Cloud project. Queries use a common EPSG:4326 grid with nominal 10 m scale. dw_n and dw_previous_n count valid observations, not distinct days. Default minimum is three in each year. dw_change is current minus prior annual mean and requires both years. No interpolation between products. Missing observations stay null. A land-cover class or probability cannot establish facility status, type, accuracy or completeness.

Run from a Processing model or batch job with MODE, PROJECT, YEAR, MIN_IMAGES, BATCHES, TILE_LIMIT, OFFLINE, POINTS and OUTPUT. Points are grouped by one-degree cell into batches of up to 100 distinct locations. Each successful batch is cached atomically for 30 days with an integrity digest. Rerunning identical inputs in a new output folder reuses successful batches and advances through remaining batches. The budget counts interactive evaluations, not underlying SDK HTTP retries. Three consecutive failed evaluations stop further online calls. Initialization failure skips remaining online calls. Cancellation is checked between calls. No background upload or Drive export is scheduled. The existing freshness scheduler handles statistical sources separately.

## Evidence

- [WorldCover validation](worldcover.json) uses eight ESA tiles downloaded from the public bucket, followed by packaged QGIS 3.40.6 replay. Five sets of ten Giga school coordinates near São Paulo, Mexico City, Johannesburg, Colombo and Djibouti, ten Ethiopian registry hospital points near Addis Ababa, plus two city control points in Alexandria and New York. 49 of 62 pixels were class 50. This convenience sample is not an accuracy measure. No individual facility coordinates are committed.
- Earth Engine Python SDK 1.7.57 serialized the query with the SDK offline test catalogue. QGIS tests simulate the service result, validate the change calculation, then exercise cache replay and missing data across six geographic windows. No authenticated live Earth Engine inference was available in this development environment.
- [Official data](official.csv), [national series](history.csv) and [source receipts](sources.json) cover 84 current observations and 150 national time-series cells. Singapore MOE via SingStat has 335 schools in 2025, including mixed-level schools as a separate group. Stage sums reconcile with five planning regions. Philippine Statistics Authority table 9.17 reports 114,623 authorized beds in 2024 across 17 regional rows. Bed capacity is separate from number of hospitals. Both integrations are included in scheduled facility counts. Use the existing 195-country audit with DISCOVERY for the combined CSV.

[Dynamic World V1](https://developers.google.com/earth-engine/datasets/catalog/GOOGLE_DYNAMICWORLD_V1) by Google and WRI, CC BY 4.0. [ESA WorldCover](https://esa-worldcover.org/) 2021 v200, CC BY 4.0, modified Copernicus Sentinel data. See the [previous facility evidence](../counts827b/) for Giga and registry attribution.
