# Provider capabilities

[4B source controls](provider-management.md). The selector adds shared Natural Earth 10m airport, port, road, railroad, river and lake archives. Presence in this table does not establish availability in a selected area.

Key | Service and request | Observed integration
---|---|---
gb | [geoBoundaries API](https://www.geoboundaries.org/api.html) gbOpen ALL/ALL and exact gjDownloadURL | Live catalog, EGY ADM1/2 and offline replay. Country-specific ADM0–5 availability.
ne | [Natural Earth](https://www.naturalearthdata.com/downloads/110m-cultural-vectors/110m-admin-0-countries/) 110m countries and 10m first-level divisions | Live ZIP, Arabic Egypt match. Small-scale reference only.
hdx | [Egypt COD-AB](https://data.humdata.org/dataset/cod-ab-egy) | Live single GeoJSON collection ZIP. Tested ADM1/2 with parent codes. Check exact membership before requesting 0 or 3.
osm | [Geofabrik region index](https://download.geofabrik.de/index-v1.json) | Live [Egypt PBF](https://download.geofabrik.de/africa/egypt.html) and offline replay. Use region property id, subject to download limits.
overpass | [Overpass public instance](https://dev.overpass-api.de/overpass-doc/en/preface/commons.html) | Experimental. XML fixture passed. Unusable response and HTTP 502 in live probes. Use Geofabrik.
local | Local vector, ZIP or GeoTIFF | Offline. See [inputs](architecture.md).
worldpop | [WorldPop](https://www.worldpop.org/) 2000–2020 unconstrained population count, iso EGY | Live 3 arc second TIFF. This series is historical.
dem | [Copernicus DEM GLO-30](https://registry.opendata.aws/copernicus-dem/) | Live DSM tile. Elevations include buildings and canopy.
cover | [ESA WorldCover](https://esa-worldcover.org/en/data-access) 2021 v200 | Live 10 m land cover tile. For both tile sources use integer lon and lat of southwest corner (27,30 tested), multiples of three for cover.
hydro | [HydroBASINS](https://www.hydrosheds.org/products/hydrobasins) standard regional v1c | Greenland v1c level 03 imported with ID fields. Review invalid geometries before overlay.
climate | [WorldClim 2.1](https://www.worldclim.org/data/worldclim21.html) | Local licensed files only. Automated access terms unconfirmed.
places | Natural Earth 10m populated places | 12 regional samples, see [matrix](../qa/phase4a1/international-validation.md).
hydrosheds | [Core grids](https://www.hydrosheds.org/products/hydrosheds) | Licensed local import only. Use category for direction codes.

### OSM selection

Use categories schools, universities, colleges, hospitals, clinics, pharmacies, worship, police, fire, roads, railways, buildings, transit, parks, water or hotels. These correspond to amenity values school, university, college, hospital, clinic, pharmacy, place_of_worship, police and fire_station, then highway, railway, building, public_transport, leisure=park, natural=water and tourism=hotel. Presence tests include negative and historical values where tagged. Inspect raw tags. Add exact matches with tags such as {"amenity":"library"} or an empty value for key presence. Restricted ASCII tag grammar excludes executable query fragments. Alternatives use OR. First matching tag supplies category. Preserve osm_ref (type/ID) and JSON tags. Distinct objects may represent one institution.

All requests use approved HTTPS hosts. Regional extracts scan locally. Public Overpass requires bbox no wider or taller than 0.2 degrees, split only at ±180. No bulk tiling, no automatic retry. The remote query exposes the requested extent and tags. For confidential areas, use local data or a broad regional extract. GDAL assembles ways and relations before precise filtering. Data outside regional boundaries may be incomplete. Individual geometry families are separate GeoPackages. By default data.gpkg is the first family (points preferred). Set sites true for a single representative point per valid object in data.gpkg and all original families alongside. Check excluded_invalid. Treat no matches as a statement about a particular extract, query and time only.

For 1.10.1 see [provider trials](../qa/phase4b1/live-provider-gui-validation.md). Priority orders preferences. A preparation status includes local failures and cannot certify provider uptime.
