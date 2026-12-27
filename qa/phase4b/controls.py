"""Replay regional targets through QGIS controls with cached original sources."""

from world import sys, json, Path, QgsApplication, targets, OVERRIDES, select, options
from survey_tools.globe import SOURCES, key
from survey_tools.globe_window import Dialog
from qgis.PyQt.QtCore import QEventLoop, QTimer, Qt
from qgis.PyQt.QtTest import QTest
from unittest.mock import patch
from time import monotonic
import resource, hashlib, traceback


def run(cache, dest, start, stride):
    d = Dialog(None, start % 2 == 1, cache)
    d.show()

    def press(b):
        settled = []
        loop = QEventLoop()

        def finished(result):
            settled.append(result)
            loop.quit()

        timer = QTimer()
        timer.setSingleShot(True)
        timer.timeout.connect(loop.quit)
        timer.start(120000)
        d.settled.connect(finished)
        b.click()
        if d.job:
            loop.exec_()
        d.settled.disconnect(finished)
        assert settled == [True], d.info.text()

    press(d.world)
    for number, (_, iso, *names) in enumerate(targets()):
        if number % stride != start:
            continue
        provider, level = OVERRIDES.get(iso, ("ne", 1))
        loaded = False
        for i, name in enumerate(names):
            if sys.argv[5:] and f"{iso}{i}" not in sys.argv[5:]:
                continue
            t = monotonic()
            row = dict(iso=iso, request=name, status="FAILED")
            try:
                d.nav.setCurrentIndex(0)
                d.set_rows([])
                if not loaded:
                    d.search.setText(iso)
                    d.search_all()
                    d.country.setCurrentIndex(d.country.findData(iso))
                    assert d.country.currentData() == iso
                    d.provider.setCurrentIndex(int(provider == "ne"))
                    d.level.setCurrentIndex(d.level.findData(level))
                    press(d.fetch)
                    loaded = True
                chosen = select(iso, name, d.entries)
                r = chosen[0]
                ids = set(r.get("members", [r["id"]]))
                d.filter.setText(name)
                d.search_all()
                row["query_hits"] = len(d.indices)
                d.highlight([item for item in d.entries if item["id"] in ids])
                assert len(d.highlights()) == len(ids)
                QTest.mouseClick(d.add, Qt.LeftButton)
                d.dissolve.setChecked(len(ids) > 1)
                assert {item["id"] for item in d.rows} == ids
                row["selection"] = [key(item) for item in d.rows]
                d.map.fit()
                app.processEvents()
                d.map.canvas.waitWhileRendering()
                d.nav.setCurrentIndex(1)
                d.source.setCurrentIndex(SOURCES.index("reference"))
                d.nav.setCurrentIndex(2)
                categories = ["roads", "airports", ["lakes", "rivers", "ports"][i]]
                for w in d.items():
                    w.setCheckState(
                        Qt.Checked
                        if w.data(Qt.UserRole) in categories
                        else Qt.Unchecked
                    )
                d.nav.setCurrentIndex(3)
                d.operation.setCurrentIndex(0)
                d.recommend()
                if d.crs.crs().isGeographic():
                    d.operation.setCurrentIndex(1)
                row["epsg"] = d.crs.crs().authid()
                expected = options(chosen, categories)
                assert row["epsg"] == f"EPSG:{expected['epsg']}"
                d.nav.setCurrentIndex(5)
                d.profile.setCurrentIndex(start % 2)
                doc = d.snapshot()
                d.set_rows([])
                d.apply(doc)
                assert doc == d.snapshot()
                d.nav.setCurrentIndex(6)
                root = dest / f"{iso}{i}"
                d.output.setText(str(root))
                press(d.start)
                parts = json.loads((root / "complete/summary.json").read_bytes())
                for part in parts:
                    folder = root / part["name"]
                    assert (
                        hashlib.sha256((folder / "data.gpkg").read_bytes()).hexdigest()
                        == part["sha256"]
                    )
                    assert json.loads((folder / "metadata.json").read_bytes())[
                        "sources"
                    ]
                row.update(
                    counts={p["name"]: p["count"] for p in parts[1:]},
                    profile=doc["settings"]["profile"],
                    status="CACHED REAL-DATA GUI VERIFIED",
                )
            except Exception as e:
                row["error"] = str(e)[:170]
                traceback.print_exc()
            row.update(
                seconds=round(monotonic() - t, 3),
                rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            )
            print(json.dumps(row, ensure_ascii=False), flush=True)
    d.close()


if __name__ == "__main__":
    app = QgsApplication([], True)
    app.initQgis()
    with patch(
        "survey_tools.geo_store.transfer",
        side_effect=AssertionError("Unexpected network"),
    ) as guard:
        run(Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]))
        guard.assert_not_called()
    app.exitQgis()
