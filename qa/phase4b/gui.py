"""Real Qt interaction with the offline QGIS application, no live dependency."""

import os, sys, json, time, traceback, resource
from pathlib import Path

sys.path[:0] = [".", "/usr/share/qgis/python/plugins"]
from qgis.core import QgsApplication
from qgis.PyQt.QtCore import QEventLoop, QTimer, Qt, QEvent
from qgis.PyQt.QtWidgets import QApplication
from survey_tools.globe_window import Dialog
from survey_tools.globe import key, SOURCES
from unittest.mock import patch

CASES = [
    ("A", "ZAF", "Gauteng", "Johannesburg"),
    ("B", "NGA", "Kano", ""),
    ("C", "SAU", "الرياض", ""),
    ("D", "JPN", "東京", ""),
    ("E", "ITA", "Lazio", ""),
    ("F", "GRC", "Kriti", ""),
    ("G", "CAN", "Ontario", ""),
    ("H", "MEX", "MEX-2727", "MexicoCity"),
    ("I", "BRA", "São Paulo", ""),
    ("J", "CHL", "CHL-2698", "Santiago"),
    ("K", "AUS", "Queensland", ""),
    ("L", "NZL", "Auckland", "Auckland"),
    ("M", "FJI", "Eastern", ""),
    ("N", "EGY", "Alexandria", "sites"),
    ("O", "DEU", "Bayern", ""),
    ("O2", "ITA", "Piemonte", ""),
    ("P", "KEN", "Nairobi", ""),
    ("R", "IND", "Delhi", "NewDelhi"),
]


def run(case, iso, query, pbf, main, cache, osm):
    start = time.monotonic()
    d = Dialog(None, case in ["C", "H", "P"], cache)
    d.resize(1150, 730)
    d.show()
    app.processEvents()
    result = dict(
        case=case, iso=iso, query=query, source=pbf or "Natural Earth", status="FAILED"
    )
    folder = main / case
    folder.mkdir()

    def shot(name):
        app.processEvents()
        d.map.canvas.waitWhileRendering()
        app.processEvents()
        assert d.grab().save(str(folder / (name + ".png")))

    def action(b):
        ok = []
        loop = QEventLoop()
        timer = QTimer()
        timer.setSingleShot(True)

        def done(flag):
            ok.append(flag)
            loop.quit()

        d.settled.connect(done)
        timer.timeout.connect(loop.quit)
        timer.start(190000)
        b() if callable(b) else b.click()
        if d.job:
            loop.exec_()
        d.settled.disconnect(done)
        assert ok == [True], d.info.text()

    def choose(code, name):
        d.search.clear()
        d.country_list()
        d.country.setCurrentIndex(d.country.findData(code))
        assert d.country.currentData() == code
        d.provider.setCurrentIndex(0 if code in ("ITA", "KEN") else 1)
        d.level.setCurrentIndex(d.level.findData(2 if code == "ITA" else 1))
        action(d.fetch)
        d.filter.setText(name)
        d.search_all()
        if not d.indices and code in ("SAU", "JPN"):
            result["alias_miss"] = name
            d.filter.setText({"SAU": "Riyadh", "JPN": "Tokyo"}[code])
            d.search_all()
        assert d.indices, (name, str(d.info.text()))
        d.regions.setCurrentIndex(d.model.index(0))
        d.add.click()
        d.filter.clear()
        d.filter_rows()

    try:
        action(d.world)
        if case == "A":
            shot("world")
        if case == "N":
            d.country.setCurrentIndex(d.country.findData(iso))
            d.provider.setCurrentIndex(2)
            d.level.setCurrentIndex(d.level.findData(1))
            action(d.fetch)
            d.filter.setText(query)
            d.search_all()
            assert len(d.indices) == 1
            d.regions.setCurrentIndex(d.model.index(0))
            action(d.parent_filter)
            assert all(r["parent"] for r in d.entries)
            result["candidates"] = sum(r["candidate"] for r in d.entries)
            d.regions.selectAll()
            with patch.object(d, "confirm", return_value=True):
                d.add.click()
        else:
            choose(iso, query)
        if case == "K":
            d.highlight([r for r in d.entries if r["name"] == "New South Wales"])
            d.add.click()
        if case == "O":
            choose("AUT", "Salzburg")
        if case == "O2":
            choose("CHE", "Ticino")
        d.map.fit()
        assert d.rows
        result["selected"] = [key(r) for r in d.rows]
        preset = d.snapshot()
        d.set_rows([])
        d.apply(preset)
        assert result["selected"] == [key(r) for r in d.rows]
        shot("selection")
        d.nav.setCurrentIndex(1)
        d.source.setCurrentIndex(SOURCES.index("local_osm" if pbf else "reference"))
        if pbf:
            d.local.setText(str(osm / (pbf + ".pbf")))
        if case == "N":
            d.source.setCurrentIndex(SOURCES.index("local"))
            d.local.setText(str(osm / "sites" / "data.gpkg"))
        if case == "A":
            shot("provider")
        d.nav.setCurrentIndex(2)
        for w in d.items():
            if w.data(Qt.UserRole) in (
                ("schools", "hospitals", "clinics", "pharmacies", "universities")
                if pbf
                else ("roads", "airports")
            ):
                w.setCheckState(Qt.Checked)
        if case == "A":
            shot("categories")
        d.duplicates.setChecked(bool(pbf) and case != "N")
        d.nav.setCurrentIndex(3)
        d.operation.setCurrentIndex(1)
        if case == "A":
            shot("crs")
        d.nav.setCurrentIndex(4)
        if case == "A":
            shot("quality")
        d.nav.setCurrentIndex(5)
        compare = os.environ.get("ATLAS_COMPARE") == "1"
        d.profile.setCurrentIndex(1 if compare else 0)
        if compare and case in ("O", "O2"):
            d.dissolve.setChecked(True)
        result.update(profile=d.profile.currentText(), dissolve=d.dissolve.isChecked())
        if case == "A":
            shot("low")
        d.nav.setCurrentIndex(6)
        d.output.setText(str(folder / "prepared"))
        d.atlas.setChecked(case not in ("M", "O", "O2", "P"))
        if case == "A":
            QTimer.singleShot(0, lambda: shot("progress"))
        if compare and case == "R":
            d.output.setText(str(folder / "stopped"))
            d.start.click()
            assert d.job
            d.pause.click()
            assert d.job.hold.is_set()
            d.stop.click()
            assert not d.job
            d.output.setText(str(folder / "prepared"))
        action(d.start)
        if compare and case == "R":
            assert not (folder / "stopped/complete/summary.json").exists()
            result["cancel_no_success"] = True
        parts = json.loads((folder / "prepared/complete/summary.json").read_bytes())
        result["outputs"] = {v["name"]: v["count"] for v in parts}
        result["atlas"] = (folder / "prepared/atlas/atlas.pdf").is_file()
        shot("result")
        result["status"] = "CACHED REAL-DATA GUI VERIFIED"
    except Exception as e:
        result["error"] = str(e)[:200]
        traceback.print_exc()
        shot("error")
    finally:
        d.close()
        d.deleteLater()
        QApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    result.update(
        seconds=round(time.monotonic() - start, 3),
        rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    )
    print(json.dumps(result, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    app = QgsApplication([], True)
    app.initQgis()
    from processing.core.Processing import Processing

    Processing.initialize()
    main, cache, osm = map(Path, sys.argv[1:4])
    main.mkdir()
    with patch(
        "survey_tools.geo_store.transfer", side_effect=AssertionError("offline")
    ) as guard:
        for args in CASES:
            if not sys.argv[4:] or args[0] in sys.argv[4:]:
                run(*args, main, cache, osm)
        guard.assert_not_called()
    app.exitQgis()
