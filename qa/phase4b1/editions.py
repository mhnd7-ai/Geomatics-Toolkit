"""Opt-in country-specific boundary transfers with a shared reference cache.
Use an isolated cache. Report observed transfers rather than infer them from mode.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from live import flow, geo_store, record, calls, patch, json, QgsApplication
from grouped import execute
from survey_tools.globe import SOURCES, key
from qgis.PyQt.QtCore import Qt
from survey_tools.globe_panels import compare


def run(cache, out):
    d = flow.Dialog(None, False, cache)
    d.show()
    d.offline.setChecked(False)
    d.download_mb.setValue(256 if "--retry" in sys.argv else 52)
    assert execute(d, d.world.click)
    for iso in (
        "ZAF",
        "KEN",
        "JPN",
        "SAU",
        "DEU",
        "GRC",
        "MEX",
        "CRI",
        "CHL",
        "PER",
        "AUS",
        "NZL",
    ):
        if "--retry" in sys.argv and iso not in ("JPN", "AUS", "CHL", "NZL"):
            continue
        previous = len(calls)
        result = dict(iso=iso, status="PARTIAL")
        try:
            d.nav.setCurrentIndex(0)
            d.set_rows([])
            d.search.setText(iso)
            d.search_all()
            d.country.setCurrentIndex(d.country.findData(iso))
            assert d.country.currentData() == iso
            d.provider.setCurrentIndex(0)
            d.level.setCurrentIndex(d.level.findData(1))
            assert d.level.currentData() == 1
            if not execute(d, d.fetch.click):
                result.update(error=d.log[-1]["error"])
                continue
            result["editions"] = len(d.entries)
            region = next(r for r in d.entries if not r["invalid"])
            result["name"] = region["name"]
            result["key"] = key(region)
            d.filter.setText(region["id"])
            d.search_all()
            d.highlight([region])
            d.add.click()
            assert d.rows == [region]
            d.map.fit()
            app.processEvents()
            d.map.canvas.waitWhileRendering()
            d.grab().save(str(out / (iso + ".png")))
            if iso in ("ZAF", "JPN", "DEU", "NZL"):
                gb = d.entries.copy()
                d.provider.setCurrentIndex(1)
                d.level.setCurrentIndex(d.level.findData(1))
                if execute(d, d.fetch.click):
                    (out / (iso + ".txt")).write_text(
                        compare(gb, d.entries, lambda: None), encoding="utf8"
                    )
            d.source.setCurrentIndex(SOURCES.index("reference"))
            for w in d.items():
                w.setCheckState(
                    Qt.Checked
                    if w.data(Qt.UserRole) in ("rivers", "roads")
                    else Qt.Unchecked
                )
            d.operation.setCurrentIndex(1)
            d.recommend()
            d.nav.setCurrentIndex(6)
            d.output.setText(str(out / iso))
            if not execute(d, d.start.click):
                result["error"] = d.log[-1]["error"]
                continue
            parts = json.loads((out / iso / "complete/summary.json").read_bytes())
            import hashlib

            for part in parts:
                base = out / iso / part["name"]
                assert (
                    hashlib.sha256((base / "data.gpkg").read_bytes()).hexdigest()
                    == part["sha256"]
                )
                assert json.loads((base / "metadata.json").read_bytes())["sources"]
            result["counts"] = {p["name"]: p["count"] for p in parts}
            result["status"] = (
                "LIVE GUI END-TO-END VERIFIED"
                if len(calls) > previous
                else "CACHED REAL-DATA GUI VERIFIED"
            )
        except Exception as exc:
            result["error"] = str(exc)[:160]
        finally:
            result["transfers"] = len(calls) - previous
            print(json.dumps(result, ensure_ascii=False), flush=True)
    d.close()


if __name__ == "__main__":
    app = QgsApplication([], True)
    app.initQgis()
    dest = Path(sys.argv[2])
    dest.mkdir()
    with patch.object(geo_store, "transfer", record):
        run(Path(sys.argv[1]), dest)
    app.exitQgis()
