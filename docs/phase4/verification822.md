# F8.2.2 • National context for health access atlases (experimental)

Use Processing → surveytools:health_access_atlas. All additions are optional.
Read access.json beside the PDF. National totals are never divided among districts.

- GLOBAL_CHECK contacts the World Bank (SP.POP.TOTL), UN WPP 2024 medium
  (thousands converted to people, projection from 2024), WHO WHS6_102
  (beds per 10,000), OECD Hospitals (all ownership, counts) and UNESCO UIS
  GER.1 (primary gross enrolment, from 2020, can exceed 100%).
  Uses the latest observation through the current year within each configured series.
  New dataset editions require review. World Bank preferred, WPP fallback.
  Shared upstream data means agreement does not prove accuracy.
  Availability measures responding series out of five (six for EU countries), never facility completeness.
  OFFLINE replays validated cache entries. Missing indicators stay absent.
  The UN statistics office directory is a reference snapshot with selected
  updated links. Some domains are historical. Never automatically follow them.
- REFERENCE accepts trusted UTF-8 CSV, active sheet XLSX (openpyxl), or
  ruled text PDF with repeated headers (pdfplumber). Install optional readers
  in the host Python. No OCR. Normalize columns before use. Only national totals
  with identical definitions and scope should be submitted together.

      iso,year,unit,count,source,family,license
      EGY,2022,hospitals,9,Example registry,SurveyA,synthetic
      EGY,2022,people,500,Example census,CensusB,synthetic

  Give mirrors the same upstream family, including WorldBank or OECD.
  Review declared independence manually. Only matching years and units compare.
- BUILT accepts a single-band satellite-derived built-up fraction [0,1].
  Each page's audit records valid samples, missing samples and mean at interior
  sites. This does not classify buildings or measure national hospital coverage.
  Supply an appropriate vintage and keep raster attribution separately.

Offline packaged test: qa/phase4c4/host.py invokes check822.py. It substitutes
synthetic sites in six geographic windows and checks CSV and raster handling.
The world matrix additionally runs the existing administrative atlas replay.

EU countries also request Eurostat demo_pjan (January 1, last five periods).
Keep this separate from mid-year estimates. reference_only lists discovery
portals, not evidence of a download or a licence. Inspect the actual receipts.

## F8.2.3

Enable GLOBAL_CHECK on the health access atlas to look up Egypt's latest
CAPMAS health bulletin (Poppler pdftotext on PATH, matching ten-year sector
tables within the first 40 pages) or the US CMS Hospital General Information
release (Medicare IDs by state only). Failed validation leaves the total
absent. Consult access.json for the release, page numbers and failures.
The existing office directory remains reference-only outside implemented adapters.

- SCAN extracts numeric lines from the first five pages of a trusted local
  PDF using pdftoppm and Tesseract with English and optionally Arabic.
  OCR candidates go to the JSON for manual review, never into official totals.
- ROSTER accepts a complete user-supplied UTF-8 CSV with columns
  iso,area,official_id,uid. Use one row per official hospital. Give the
  polygon label and leave uid empty if unmatched. Supply exact mapped hospital
  UIDs from sites.geojson after reviewing matches for the same date and scope.
  The percentage depends on this denominator. It excludes nearest-only sites.
- COVER_CHECK fetches at most three ESA WorldCover 2021 tiles (180 MiB
  limit each) prioritising those with most interior points. Missing pixels
  and skipped tiles are explicit. Class 50 indicates built land only.
  Offline mode never downloads tiles.
- Provenance flags related labels and four known declared licence IDs.
  This cannot establish independence or permission to redistribute.
