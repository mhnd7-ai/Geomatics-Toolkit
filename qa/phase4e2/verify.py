"""Offline fixtures for catalog changes and multilingual cache searches."""
from pathlib import Path
import hashlib
import json
import time
from unittest.mock import patch

from survey_tools.geo_catalog import GB, discover
from survey_tools.geo_store import Cache, GeoError
from survey_tools.globe_index import observe, resolve, search, source_key, clear


def check(*args):
    pass


def seed(cache, kind, url, data):
    key = source_key(kind, url)
    blob = cache.root / (key + ".blob")
    payload = json.dumps(data, ensure_ascii=False).encode()
    blob.write_bytes(payload)
    blob.with_suffix(".json").write_text(json.dumps(dict(
        key=key, sha256=hashlib.sha256(payload).hexdigest(), bytes=len(payload),
        created=time.time(), retrieved="2026-01-01", host="www.geoboundaries.org"
    )), encoding="utf8")
    return key


def verify(tmp):
    root = Path(tmp) / "index-test"
    cache = Cache(root, offline=True)
    entries = [dict(boundaryISO="EGY", boundaryName="Egypt", boundaryID=f"id-{n}",
                    boundaryType=f"ADM{n}", boundaryLicense="CC BY 4.0", boundarySource="fixture",
                    gjDownloadURL=f"https://www.geoboundaries.org/fixture-{n}.geojson")
               for n in (1, 2)]
    first = discover(entries)
    observe(cache, first, entries, [], check)
    assert not first["EGY"].get("changes")
    updated = [dict(entries[0], boundaryID="revised"), entries[1]]
    current = discover(updated)
    observe(cache, current, updated, [], check)
    assert "id-1 → revised" in current["EGY"]["changes"][0]
    duplicate = updated + [updated[1], dict(updated[0], boundaryISO="XZZ")]
    conflicts = discover(duplicate)
    observe(cache, conflicts, duplicate, [], check)
    assert not conflicts["EGY"]["levels"] and conflicts["XZZ"]["issues"]

    seed(cache, "json", GB, updated)
    languages = ["القَاهِرَة", "Cairo", "Le Caire", "Kairo", "カイロ", "开罗", "Каир",
                 "카이로", "Κάιρο", "काहिरा", "El Cairo", "Kahire", "القاهرة", "Cairo City"]
    props = dict(shapeID="R-123", shapeName="Cairo")
    props.update({f"name_{i}": value for i, value in enumerate(languages)})
    feature = dict(type="Feature", properties=props, geometry=dict(
        type="Polygon", coordinates=[[[31,30],[31,31],[32,31],[32,30],[31,30]]]))
    payload = dict(type="FeatureCollection", features=[feature])
    url = updated[0]["gjDownloadURL"]
    k = seed(cache, "geojson", url, payload)
    seed(cache, "geojson", updated[1]["gjDownloadURL"], payload)

    def find(q):
        return search(Cache(root), q, check, check)

    with patch("survey_tools.geo_store.transfer", side_effect=AssertionError("network")):
        hits = find("القاهرة")
        assert [h[2] for h in hits] == [1, 2]
        with patch("survey_tools.globe_index.names", side_effect=AssertionError("rebuild")):
            for query in languages + ["R-١٢٣", "cAiRo"]:
                assert find(query) == hits, query
        assert resolve(Cache(root), hits[0], check, check)[0]["id"] == "R-123"
        props["shapeID"] = "new"
        seed(cache, "geojson", url, payload)
        assert len(find("R-123")) == 1 and len(find("new")) == 1
        try:
            resolve(cache, hits[0], check, check)
        except GeoError:
            pass
        else:
            raise AssertionError("stale selection")
        cache.manage(check, k)
        assert not find("new")
        clear(cache, check)
        assert len(find("Cairo")) == 1
        (root / (source_key("geojson", updated[1]["gjDownloadURL"]) + ".blob")).write_bytes(b"bad")
        assert not find("Cairo")
