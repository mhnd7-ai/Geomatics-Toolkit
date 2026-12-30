"""Data contracts independent of PyQGIS. Never substitute another boundary level."""

import json
import math
import re
import unicodedata
from dataclasses import asdict, dataclass
from urllib.parse import urlencode
from .geo_store import GeoError

GB = "https://www.geoboundaries.org/api/current/gbOpen/ALL/ALL/"
NE = "https://naturalearth.s3.amazonaws.com/110m_cultural/ne_110m_admin_0_countries.zip"
INDEX = "https://download.geofabrik.de/index-v1.json"
HDX = "https://data.humdata.org/dataset/b90d81ba-7c7a-4283-9899-827480d80a79/resource/ed434b8a-450b-4bbe-b604-c731ca82a0d7/download/egy_admin_boundaries.geojson.zip"
OVER = "https://overpass-api.de/api/interpreter"
OSM = "© OpenStreetMap contributors https://www.openstreetmap.org/copyright"
TAGS = {
    k: ("amenity", v)
    for k, v in zip(
        "schools universities colleges hospitals clinics pharmacies worship police fire".split(),
        "school university college hospital clinic pharmacy place_of_worship police fire_station".split(),
    )
}
EXTRA_TAGS = dict(
    kindergarten=("amenity", "kindergarten"),
    training=("amenity", "training"),
    dentists=("amenity", "dentist"),
    centres=("healthcare", "centre"),
    buses=("amenity", "bus_station"),
    airports=("aeroway", "aerodrome"),
    ports=("industrial", "port"),
    government=("office", "government"),
    post=("amenity", "post_office"),
    residential=("landuse", "residential"),
    commercial=("landuse", "commercial"),
    industrial=("landuse", "industrial"),
    rivers=("waterway", "river"),
    lakes=("water", "lake"),
    forests=("landuse", "forest"),
    coast=("natural", "coastline"),
    tourism=("tourism", ""),
    sports=("leisure", "sports_centre"),
    library=("amenity", "library"),
    museums=("tourism", "museum"),
    mosques=("building","mosque"),
    churches=("building","church"),
    restaurants=("amenity","restaurant"),
    cafes=("amenity","cafe"),
    attractions=("tourism","attraction"),
    factories=("man_made","works"),
    power_plants=("power","plant"),
    substations=("power","substation"),
    water_works=("man_made","water_works"),
    wastewater=("man_made","wastewater_plant"),
    water_towers=("man_made","water_tower"),
    bus_stops=("highway","bus_stop"),
    railway_stations=("railway","station"),
    tram_stops=("railway","tram_stop"),
)
TAGS.update(
    roads=("highway", ""),
    railways=("railway", ""),
    buildings=("building", ""),
    transit=("public_transport", ""),
    parks=("leisure", "park"),
    water=("natural", "water"),
    hotels=("tourism", "hotel"),
)


@dataclass(frozen=True)
class Provider:
    name: str
    dataset: str
    url: str
    license: str
    attribution: str
    types: str = "vector"
    levels: str = ""
    resolution: str = ""
    status: str = "available"
    coverage: str = "global where available"
    crs: str = "EPSG:4326"

    def metadata(self, **values):
        return dict(
            {**asdict(self), "version": None, "published": None, "retrieved": None},
            **values,
        )


REGIONS = NE.replace("110m", "10m").replace(
    "admin_0_countries", "admin_1_states_provinces"
)
PLACES = NE.replace("110m", "10m").replace("admin_0_countries", "populated_places")
PROVIDERS = {
    "places": Provider(
        "Natural Earth",
        "Populated places",
        PLACES,
        "Public domain",
        "Made with Natural Earth",
        "point",
        resolution="1:10m",
    ),
    "gb": Provider(
        "geoBoundaries",
        "gbOpen",
        GB,
        "per release",
        "Runfola et al. 2020, geoBoundaries",
        "polygon",
        "ADM0–5 by catalog",
    ),
    "ne": Provider(
        "Natural Earth",
        "Admin 0 countries and Admin 1 subdivisions",
        NE,
        "Public domain",
        "Made with Natural Earth",
        "polygon",
        "ADM0, ADM1",
        "1:110m / 1:10m",
    ),
    "hdx": Provider(
        "HDX",
        "Egypt COD-AB",
        HDX,
        "CC BY-IGO",
        "CAPMAS / OCHA via HDX",
        "polygon",
        "ADM0–3",
        coverage="EGY",
    ),
    "osm": Provider(
        "OpenStreetMap", "Geofabrik extract", INDEX, "ODbL 1.0", OSM + " via Geofabrik"
    ),
    "overpass": Provider(
        "Overpass API",
        "OpenStreetMap",
        OVER,
        "ODbL 1.0",
        OSM,
        status="bounded requests only",
    ),
    "local": Provider(
        "Local",
        "Owner supplied",
        "",
        "Check owner terms",
        "Owner supplied",
        "vector/raster",
        coverage="file",
        crs="from file",
    ),
    "worldpop": Provider(
        "WorldPop",
        "Unconstrained counts 2000–2020",
        "https://data.worldpop.org/GIS/Population/Global_2000_2020/2020/",
        "CC BY 4.0",
        "WorldPop, University of Southampton. Cite country dataset DOI",
        "raster",
        resolution="3 arc seconds",
    ),
    "dem": Provider(
        "Copernicus",
        "GLO-30 public DSM",
        "https://copernicus-dem-30m.s3.amazonaws.com/",
        "Copernicus DEM licence",
        "© DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA, all rights reserved",
        "raster",
        resolution="30 m nominal",
    ),
    "cover": Provider(
        "ESA",
        "WorldCover 2021",
        "https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/",
        "CC BY 4.0",
        "© ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021) processed by ESA WorldCover consortium",
        "raster",
        resolution="10 m",
    ),
    "hydro": Provider(
        "HydroSHEDS",
        "HydroBASINS standard",
        "https://data.hydrosheds.org/file/hydrobasins/standard/",
        "HydroSHEDS product licence",
        "Lehner and Grill 2013, HydroBASINS",
        "polygon",
        resolution="basin hierarchy 01–12",
        status="requires acceptance",
    ),
    "hydrosheds": Provider(
        "HydroSHEDS",
        "Core grids",
        "https://www.hydrosheds.org/products/hydrosheds",
        "Check product licence",
        "Cite selected product",
        "raster",
        status="local import only",
    ),
    "climate": Provider(
        "WorldClim",
        "WorldClim 2.1",
        "https://www.worldclim.org/data/worldclim21.html",
        "Check terms",
        "Fick and Hijmans 2017",
        "raster",
        status="local import only",
    ),
}


def boundary_rows(path):
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    wrapped = isinstance(data,dict) and set(data)=={"data"}
    rows = data["data"] if wrapped else data
    if not isinstance(rows,list) or not rows:
        raise GeoError("Invalid boundary catalog")
    required = ("boundaryISO","boundaryType","gjDownloadURL","boundaryID","boundaryName")
    normalized = wrapped
    fields = {key.casefold():key for key in required+(
        "boundarySource","boundaryLicense","boundaryYearRepresented","boundaryCanonical",
        "sourceDataUpdateDate","licenseSource","admUnitCount")}
    for row in rows:
        if not isinstance(row,dict):
            raise GeoError("Invalid boundary row")
        for key in tuple(row):
            canonical = fields.get(key.replace("_","").casefold())
            if canonical and canonical!=key:
                if canonical in row:
                    raise GeoError("Ambiguous boundary columns")
                row[canonical] = row.pop(key)
                normalized = True
        if not all(isinstance(row.get(k),str) and row[k].strip() for k in required):
            raise GeoError("Incomplete boundary row")
    return rows,normalized


def catalog(cache, check, progress):
    from .resilience import record
    parsed = []

    def validate(path):
        parsed.append(boundary_rows(path))

    with cache.fetch(GB,"json",check,progress,validate=validate) as (path,receipt):
        rows,normalized = parsed[-1] if parsed else boundary_rows(path)
        if normalized:
            receipt = dict(receipt,normalized_columns=True)
            record("geoboundaries","recovered_catalog_columns")
    return rows,receipt


def folded(s):
    return " ".join(
        "".join(
            c
            for c in unicodedata.normalize("NFKD", s.casefold())
            if not unicodedata.combining(c)
        ).split()
    )


def discover(rows, query="", iso=""):
    result = {}
    for r in rows:
        k = r["boundaryISO"]
        if iso and k != iso:
            continue
        name = r["boundaryName"]
        if folded(query) not in folded(name + " " + k):
            continue
        result.setdefault(k, {"name": name, "levels": {}})["levels"][
            r["boundaryType"]
        ] = dict(
            id=r["boundaryID"],
            term=r.get("boundaryCanonical"),
            year=r.get("boundaryYearRepresented"),
            count=r.get("admUnitCount"),
        )
    from .geo_entities import TERMS

    for key, data in result.items():
        data["terminology_hints"] = TERMS.get(key, ())
    return result


def bounds(box):
    if (
        not isinstance(box, (tuple, list))
        or len(box) != 4
        or not all(type(x) in (int, float) and math.isfinite(x) for x in box)
    ):
        raise GeoError("Expected west south east north")
    w, s, e, n = box
    if not (
        -180 <= w <= 180
        and -180 <= e <= 180
        and -90 <= s < n <= 90
        and (w != e and (w, e) != (180, -180))
    ):
        raise GeoError("Invalid geographic extent")
    return w, s, e, n


def recommend(box, purpose="distance"):
    w, s, e, n = bounds(box)
    if purpose not in ("area", "distance", "display"):
        raise GeoError("Unknown CRS purpose")
    if purpose == "display":
        return "EPSG:4326"
    if purpose == "area":
        return "EPSG:6933" if -86 <= s and n <= 86 else "geodesic"
    if s >= 84:
        return "EPSG:32661"
    if n <= -80:
        return "EPSG:32761"
    if w > e or n > 84 or s < -80 or s < 0 < n or n - s > 8:
        return "geodesic"

    def zone(x, y):
        if 56 <= y < 64 and 3 <= x < 12:
            return 32
        if 72 <= y < 84 and 0 <= x < 42:
            return 31 + 2 * sum(x >= k for k in (9, 21, 33))
        return min(60, int((x + 180) // 6) + 1)

    zones = {
        zone(x, y)
        for x in (w, math.nextafter(e, w))
        for y in (s, math.nextafter(n, s), *[k for k in [56, 64, 72] if s < k < n])
    }
    if len(zones) != 1:
        return "geodesic"
    return f"EPSG:{(32600 if s >= 0 else 32700) + zones.pop()}"


def filters(o):
    tags = o.get("tags", {})
    if (
        not isinstance(tags, dict)
        or len(tags) > 16
        or not all(
            isinstance(v, str)
            and re.fullmatch("[a-zA-Z0-9:_-]{1,64}", k)
            and re.fullmatch("[a-zA-Z0-9:_-]{0,64}", v)
            for k, v in tags.items()
        )
    ):
        raise GeoError("Invalid OSM filter")
    categories = o.get("categories", [])
    if (
        not isinstance(categories, list)
        or len(categories) > len(TAGS) + len(EXTRA_TAGS)
        or not all(isinstance(k, str) and k in (TAGS | EXTRA_TAGS) for k in categories)
    ):
        raise GeoError("Unknown category")
    pairs = [(TAGS | EXTRA_TAGS)[k] for k in categories] + list(tags.items())
    if not pairs:
        raise GeoError("Choose OSM tags")
    return list(dict.fromkeys(pairs))


def queries(o):
    w, s, e, n = bounds(o.get("bbox"))
    if (e - w if w < e else 360 + e - w) > 0.2 or n - s > 0.2:
        raise GeoError("Use a regional PBF for bulk requests")
    selectors = [f'["{k}"="{v}"]' if v else f'["{k}"]' for k, v in filters(o)]
    from .geo_store import managed

    endpoint = {"public": OVER, "managed": managed()}.get(o.get("endpoint", "public"))
    if not endpoint:
        raise GeoError("Endpoint not approved or unavailable")
    span = o.get("max_span", 0.1 if len(selectors) > 8 else 0.2)
    tiles = []
    for left, right in [(w, e)] if w < e else [(w, 180), (-180, e)]:
        if left == right:
            continue
        nx, ny = math.ceil((right - left) / span), math.ceil((n - s) / span)
        if nx * ny + len(tiles) > 4:
            raise GeoError("Use regional data instead of bulk queries")
        dx, dy = (right - left) / nx, (n - s) / ny
        tiles.extend(
            (left + i * dx, s + j * dy, left + (i + 1) * dx, s + (j + 1) * dy)
            for i in range(nx)
            for j in range(ny)
        )
    for left, s, right, n in tiles:
        if left == right:
            continue
        terms = "".join(f"nwr{t}({s},{left},{n},{right});" for t in selectors)
        query = (
            f"[out:xml][timeout:25][maxsize:33554432];({terms});(._;>>;);out body asc;"
        )
        yield endpoint + "?" + urlencode({"data": query})


def specialized(provider, o):
    base = PROVIDERS[provider].url
    if provider == "worldpop":
        iso = o.get("iso", "")
        if not re.fullmatch("[A-Z]{3}", iso):
            raise GeoError("Expected ISO3")
        year = o.get("year", 2020)
        if type(year) != int or year not in range(2000, 2021):
            raise GeoError("WorldPop count series 2000–2020")
        return base.replace(
            "/2020/", f"/{year}/"
        ) + iso + "/" + iso.lower() + f"_ppp_{year}.tif", str(year)
    if provider == "hydro":
        region = o.get("region")
        if (
            region not in ("af", "ar", "as", "au", "eu", "gr", "na", "sa", "si")
            or o.get("accepted_license") is not True
        ):
            raise GeoError("Check HydroBASINS region and license")
        return base + f"hybas_{region}_lev01-12_v1c.zip", "v1c"
    if provider not in ("dem", "cover"):
        raise GeoError("Local import required")
    x, y = o.get("lon"), o.get("lat")
    if type(x) != int or type(y) != int or not -180 <= x < 180 or not -90 <= y < 90:
        raise GeoError("Expected integer SW tile origin")
    a = f"{'S' if y < 0 else 'N'}{abs(y):02}"
    b = f"{'W' if x < 0 else 'E'}{abs(x):03}"
    if provider == "cover":
        if x % 3 or y % 3:
            raise GeoError("Expected three-degree tile origin")
        return base + f"ESA_WorldCover_10m_2021_v200_{a}{b}_Map.tif", "v200"
    tile = f"Copernicus_DSM_COG_10_{a}_00_{b}_00_DEM"
    return base + tile + "/" + tile + ".tif", "GLO-30"


def validate(o):
    keys = "provider iso region query level id parent required repair normalize encoding layer member x y source_epsg target_epsg expanded_mb bbox categories tags accepted_license lat lon operation predicate registry_only cache clear split_dateline sites profile memory_mb chunk year fallback max_span endpoint mapping policy namespaces versions types normalize_fields radius_m high fuzzy product units period variable resolution validation resampling language axis".split()
    if not isinstance(o, dict) or set(o) - set(keys):
        raise GeoError("Unknown atlas option")
    for k, v in o.items():
        if k in (
            "repair",
            "normalize",
            "accepted_license",
            "registry_only",
            "split_dateline",
            "sites",
        ):
            if type(v) != bool:
                raise GeoError("Expected boolean")
        elif k in ("source_epsg", "target_epsg", "expanded_mb", "lat", "lon", "level"):
            if type(v) != int:
                raise GeoError("Expected integer")
        elif k in ("memory_mb", "chunk", "year"):
            if type(v) != int:
                raise GeoError("Integer required")
        elif k == "mapping":
            if (
                not isinstance(v, list)
                or len(v) != 2
                or not all(
                    isinstance(d, dict) and all(isinstance(x, str) for x in d.values())
                    for d in v
                )
            ):
                raise GeoError("Two mapping objects required")
        elif k in ("namespaces", "versions", "normalize_fields"):
            if (
                not isinstance(v, list)
                or not all(isinstance(x, str) and x for x in v)
                or (k != "normalize_fields" and len(v) != 2)
            ):
                raise GeoError("Invalid source descriptors")
        elif k == "types":
            if not isinstance(v, dict):
                raise GeoError("Expected field types")
        elif k == "axis" and v != "xy":
            raise GeoError("Explicit GIS XY order required")
        elif k in ("radius_m", "high", "fuzzy", "resolution"):
            if type(v) not in (int, float) or not math.isfinite(v):
                raise GeoError("Nonfinite option")
        elif k == "max_span":
            if type(v) not in (int, float) or not 0 < v <= 0.2:
                raise GeoError("Invalid span")
        elif k == "bbox":
            bounds(v)
        elif k in ("tags", "categories"):
            filters(o)
        elif k == "cache":
            if not isinstance(v, dict) or set(v) - set(
                "days max_stale_days max_mb download_mb offline refresh connect read retries".split()
            ):
                raise GeoError("Invalid cache option")
        elif k == "required":
            if not isinstance(v, list) or not all(isinstance(s, str) for s in v):
                raise GeoError("Expected field list")
        elif not isinstance(v, str) or len(v) > 512 or not v.strip():
            raise GeoError("Expected nonempty text")
    if not 1 <= o.get("expanded_mb", 512) <= 4096:
        raise GeoError("Invalid archive limit")


def worldpop_years(cache, iso, check, progress):
    """Discover only country-specific, public WPGP unconstrained count files."""
    if not isinstance(iso, str) or not re.fullmatch("[A-Z]{3}", iso):
        raise GeoError("Choose one ISO3 country")
    url = "https://hub.worldpop.org/rest/data/pop/wpgp?iso3=" + iso
    products = {}

    def validate(path):
        products.clear()
        if path.stat().st_size > 2 * 1024**2:
            raise GeoError("WorldPop catalogue too large")
        data = json.loads(path.read_bytes())
        if not isinstance(data, dict) or not isinstance(data.get("data"), list):
            raise GeoError("Invalid WorldPop catalogue")
        for row in data["data"]:
            check()
            if not isinstance(row, dict):
                raise GeoError("Invalid WorldPop record")
            if (row.get("iso3") != iso or row.get("public") != "Y"
                    or row.get("project") != "Population Counts"):
                continue
            token = str(row.get("popyear"))
            if not re.fullmatch("[0-9]{4}", token) or not 2000 <= int(token) <= 2020:
                continue
            year = int(token)
            expected, _ = specialized("worldpop", dict(iso=iso, year=year))
            if not isinstance(row.get("files"), list) or expected not in row["files"]:
                continue
            if year in products:
                raise GeoError("Ambiguous WorldPop country edition")
            products[year] = dict(year=year, url=expected, doi=row.get("doi"), id=row.get("id"))
        if not products:
            raise GeoError("No verified WorldPop WPGP count files for this country")

    with cache.fetch(url, "json", check, progress, validate=validate) as (_, receipt):
        return dict(iso=iso, url=url, years=sorted(products), unit="people/cell",
                    editions=[products[y] for y in sorted(products)], receipt=receipt)
