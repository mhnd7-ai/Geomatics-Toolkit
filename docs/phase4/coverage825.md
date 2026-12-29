# F8.2.5 • Global and regional coverage (experimental)

In QGIS Processing run surveytools:country_coverage and choose a new folder.
Enable REPORTS for HOT common tags (up to 195 extra requests). The offline
switch replays the validated cache. Look for failures in coverage.json before
using an empty cell. The example tables below are a dated QA run, not live feeds.

| Output | Interpretation |
|---|---|
| [Countries](coverage195/countries.csv) | The same 195-country scope as F8.2.4. Each indicator has a year and source. |
| [Regions](coverage195/regions.csv) | Separate indicators and scopes, not comparable totals. |
| [Receipts](coverage195/sources.json) | National and regional sources, digests, dates, reconciliation and exceptions. |
| [Egypt](coverage195/egypt_hospitals.csv) | Public and private hospitals by governorate from CAPMAS 2024. |
| [Medicare](coverage195/medicare.csv) | IDs by state or territory, not a census of US hospitals. |

## Coverage and freshness

Six indicators: population, beds per 10,000 people, doctors, nurses and
midwives, gross primary enrolment percentage, and hospital totals.
Coverage is the proportion present. Freshness is the share of available
values no more than five calendar years old, blank if nothing is available.
The five-year window is a screening choice. Documented counts check for a
source label only. None of these measures verifies accuracy. Older years
are retained and flagged until a newer supported observation is available.
WHO Europe HFA_471 is historical and does not override an equal or newer OECD
observation. No counts are inferred from density. Review definitions locally.
The 14 directory gaps received nine office/government links and five context
references (Comoros, Eritrea, DPR Korea, Yemen and Holy See). No office
directory URL is automatically trusted as a download endpoint.

## Regional results

New official inputs are IBGE table 6579 variable 9324 (latest estimated
population in Brazilian states), Malaysia MOH public beds, Geoscience Australia
operational ambulance station records (observation year unavailable) and RBI
Table 24 on page 75 of the 2023–24 handbook (Indian government hospitals at
December 2022, requires pdftotext). In this release Indian rows sum to 38,593
versus 36,626 published. They are marked unreconciled and excluded from
national counts. Do not add values with different measurement scopes.
A missing regional dataset does not indicate zero facilities.

## Mapping

The health atlas exports mapped_regions.csv for the supplied polygons in any
supported area. Counts are strictly interior, overlapping areas can repeat
features. A zero here means no mapped objects of that kind in the selected
extract. The mapped counts in the country audit use © OpenStreetMap
contributors via HOT (ODbL, https://www.openstreetmap.org/copyright).
Only reported common tags are counted: amenity for hospital, clinic, pharmacy,
healthcare for laboratory and emergency for ambulance_station. Unlisted tags
remain blank. Do not equate objects with distinct operational establishments.
Station records from Australia are separate.

Government-to-OSM matching uses local aliases, accent and Arabic digit
normalization, category and a 100 m limit. Conflicting available addresses or
postal codes are held for review. A suggestion never proves identity. Review
the underlying data before preparing an official roster.
