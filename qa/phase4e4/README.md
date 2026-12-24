# E4 source routing and filters

Select Overpass and choose Validated cache → Geofabrik under On outage. Enter a matching Geofabrik region ID to enable the last step. Confirm geographic coverage before use. Ordinary offline runs never enable the network. The cache step permits stale but validated entries. Validation errors, cancellation and partial writes stop execution. Regional extracts can be large. The run's original metadata records successful fallback routes. The source panel shows the last preparation outcome per selection, up to 64 per source. This is no guarantee of ongoing availability.

Compound filter inspects local vectors, known OSM output fields and available cached Natural Earth or licensed HydroBASINS archives. Manual names remain available when a schema is missing. Types appear on selection. Missing fields can differ between layers. Overpass can narrow known fixed tag categories for equality and membership in AND/OR expressions. Wildcard tags remain eligible. Other checks run locally. No user-entered filter text is included in queries.

Run host.py under QGIS Python with the extracted plugin parent on PYTHONPATH. Network failures and fallback decisions use controlled doubles. No live availability claim.
