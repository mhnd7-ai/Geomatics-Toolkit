"""Optional bounded live probes, separate from deterministic CI."""
from tempfile import TemporaryDirectory
from pathlib import Path
from survey_tools.geo_catalog import worldpop_years
from survey_tools.geo_store import Cache, GeoError
from survey_tools.census_refresh import discover


def check(*args):
    pass


with TemporaryDirectory() as folder:
    root = Path(folder)
    for scope in (("EGY",1,2017), ("USA",1,2020), ("BRA",1,2022), ("IRL",1,2022)):
        target, meta = discover(scope, {scope:None}, root, check)
        print(scope, target, meta, flush=True)
    for iso in ("EGY","BRA","MEX","JPN","DEU","AUS"):
        try:
            result = worldpop_years(Cache(root),iso,check,check)
            replay = worldpop_years(Cache(root,offline=True),iso,check,check)
            assert result["editions"] == replay["editions"]
            print("WPGP", iso, result["years"], result["receipt"]["sha256"], "offline OK",flush=True)
        except GeoError as exc:
            print("WPGP", iso, "unavailable", exc,flush=True)
