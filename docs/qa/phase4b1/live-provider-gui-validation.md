# Live GUI boundary downloads

[Instrumented Qt test](../../../qa/phase4b1/editions.py) · [all attempts](live.jsonl). Actual transfers were delegated to the original downloader. A shared catalog and Natural Earth reference cache limited traffic. Each successful workflow fetched geoBoundaries ADM1 through the GUI, selected a valid region by ID, rendered, prepared available roads and rivers, checked GeoPackage hashes and source records. This is a supplementary sample independent of the 90 original locations. Live classification applies to boundary transfer, not fresh service acquisition.

Continent | ISO codes with actual live boundary success
---|---
Africa | ZAF KEN
Asia | SAU JPN
Europe | DEU GRC
North America | MEX CRI
South America | PER CHL
Oceania | AUS NZL

12 LIVE GUI END-TO-END VERIFIED after retry. First pass 1fbdeb8 had eight successful workflows and four PARTIAL at the 52 MiB limit. JPN, CHL, AUS and NZL were retried with 256 MiB on 5df2729. No failed attempt is counted as a second country. Backend comparison after loading both editions in the GUI ran for [South Africa](ZAF.txt), [Japan](JPN.txt), [Germany](DEU.txt) and [New Zealand](NZL.txt). This tests the comparison function, not a modal dialog click.

Overpass EXTERNALLY BLOCKED by [HTTP 502](overpass.txt). No endpoint rotation. Use local extracts explicitly. Fresh GUI Geofabrik, HDX and raster downloads NOT EXECUTED. HDX coverage and OSM service workflows used already acquired data. No national completeness claim.
