# Resolution of the [4A inventory](../phase4a/limitations.md)

Previous limitation | Status | Implementation and evidence
---|---|---
Public Overpass did not supply usable XML | BLOCKED | [HTTP 502](providers.txt). geo_local_osm, Geofabrik and validated cache work independently. Fixture tests cover fallback.
WorldClim rights | BLOCKED | Terms HTTP 403. [Documented local processing](raster-validation.md).
HydroBASINS download untested | COMPLETE | geo_hydro now selects hydro by default. [Greenland result](grids.txt), three geometry findings remain in the source.
Names, aliases, missing parent keys | PARTIAL | Catalog term hints, name folding, version-aware selection and [spatial review](alexandria-regression.md). No synthetic parent IDs.
Date line and general overlays | PARTIAL | Explicit vector splitting and bounded OSM windows. [CRS limits](crs-validation.md).
Automatic vertical grids | DEFERRED | No verified vertical operation or silent Z adjustment. Authorized PROJ resources required.
Raster warp and cell integrity | PARTIAL | GDAL grid and [reference checks](raster-validation.md). Geographic truth needs independent sources.
Completeness of national data | BLOCKED | No complete comparator. [Regional scope](international-validation.md).
Encoding and dimensional repair | PARTIAL | Explicit encoding, XY sheets, conservative geometry refusal. [Host tests](host.txt).
OSM relation semantics | PARTIAL | Shared GDAL decoder for local and remote. [Alexandria](alexandria-regression.md). Some relation types require a dedicated reader.
Working sets and repeated decoding | PARTIAL | [SQLite, budgets](memory-benchmarks.md), [selection reuse](reuse.txt). Native indexes still use memory.
Cancellation and locking | PARTIAL | [Chunk polling](download-recovery.md), [event loop](host.txt). Mutex and native calls can delay return.
Process restart | COMPLETE | Killed writer and validated Range replay in [unit suite](unit.txt). Unsupported responses restart.
QGIS proxy differences | PARTIAL | Thread-local simple HTTP proxy. Authenticated proxy outside scope of tested protocol.
JSON configuration | DEFERRED | Typed operations retained. Selector belongs to 4B.
Windows GIS, printed credits and final acceptance | DEFERRED | [One physical session after 4G](../phase4/FINAL_LAPTOP_ACCEPTANCE.md). No release.
