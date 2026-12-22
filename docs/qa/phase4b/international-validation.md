# International verification

[90 regional rows](regional-validation-matrix.csv) · [Country table](country-coverage-matrix.md) · [Actual outputs](integrity.json) · [GUI evidence](gui.json)

241 distinct catalog keys. 234 have gbOpen levels, 177 have Natural Earth overview metadata. Not a country count. Use qa/phase4b/world.py CACHE NEW_FOLDER with the provider files in [download](download.txt) and [GB acquisitions](gbres.txt) already cached. The test loads the catalog offline, resolves the requested region, validates a preset round trip, prepares audited exports and renders a private boundary image. Each row records wall seconds and cumulative process high-water KiB. All 90 original targets in 30 countries across six continents reached REAL-DATA BACKEND VERIFIED. Zero dropped. ISO keys identify provider scope.

Italy uses gbOpen ADM2 for regions. French regions are test-only dissolves of reference units sharing the provider region field, not direct ADM1 IDs. Norway and Chile use NE after a size guard on alternative full downloads. Aliases and IDs including the Buenos Aires province and Lima choices are explicit in world.py. These are provider representations, not assertions of current legal equivalence. Geographic diversity is sampled, not a verified climate or OSM coverage classification.

The first pass found zero matches for Nakuru, Jakarta, Bali, Jeju, Oslo, Nordland, San José and Lima. [Original counts](regions.json) are retained. The second pass adds roads to every sample. Totals are 5657 road records, 163 airports, 96 rivers, 77 lakes and 37 ports. These 6030 regional hits may include the same feature in more than one region. They do not measure service availability. SQLite quick_check, row counts, hashes and metadata references were checked for 360 GeoPackages.

[Hierarchy attempts](edges.txt) use the first target in each country. 22 produced full-resolution spatial candidates. [Seven files](hierarchy.txt) exceeded 52 MiB. [Official simplified alternatives](simplelog.txt) yielded candidate intersections separately via simplified.py. No ADM2 in this UAE catalog. Intersections can include boundary touches or different editions. No inference of exact membership.

The 20 checks per country were not all completed for each region. GUI cases, OSM, candidate review and PDF generation have narrower scope. Separate [widget scenarios](gui-test-results.md) and [additional cases](geographic-edge-cases.md).
