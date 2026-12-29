"""Run packaged Processing against a changing, then unavailable catalogue."""
import json
from pathlib import Path
from unittest.mock import patch

import processing
from survey_tools import geo_store
from survey_tools.geo_catalog import GB


def verify(tmp):
    root = tmp/"atlas74"
    countries = ["EGY","BRA","MEX","DEU","JPN","AUS"]

    def fetch(url,path,*args,**kwargs):
        assert url==GB
        rows = [dict(boundary_iso=iso,boundary_name=iso,boundary_type="ADM1",
                     boundary_id=iso+"-v1",gj_download_url=GB+"test",
                     boundary_source="fixture",boundary_license="test") for iso in countries]
        path.write_text(json.dumps(dict(data=rows)))
        return dict(bytes=path.stat().st_size)

    def run(name,action="discover"):
        result = processing.run("surveytools:geo_"+action,dict(OPTIONS=json.dumps({"cache":{"max_stale_days":2}}),OUTPUT=str(tmp/name)))
        return json.loads(Path(result["METADATA"]).read_text())

    with patch.object(geo_store,"default_root",return_value=root),patch.object(geo_store,"wait"):
        with patch.object(geo_store,"transfer",fetch):
            first = run("normal74")
        assert sorted(first["countries"])==sorted(countries)
        assert first["catalog"]["normalized_columns"]
        meta = root/(first["catalog"]["key"]+".json")
        data = json.loads(meta.read_text())
        data["created"] -= 31 * 86400
        meta.write_text(json.dumps(data))
        with patch.object(geo_store,"transfer",side_effect=geo_store.NetworkError("offline")):
            second = run("outage74")
        assert second["countries"]==first["countries"]
        assert second["catalog"]["cache"]=="verified_fallback" and second["catalog"]["stale"]
        meta.rename(meta.with_suffix(".pending"))
        health = run("health74","cache")
        assert health["cache_health"]==dict(total=1,stale=1,corrupt=0)
        assert meta.exists()
        totals = health["session_health"]["totals"]
        assert all(totals[k]>=1 for k in ("recovered_catalog_columns","recovered_stale_network","recovered_metadata"))
        print("F7.4 catalogue, outage, metadata recovery and session diagnostics passed",countries,flush=True)
