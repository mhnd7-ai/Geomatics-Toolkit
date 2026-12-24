"""Verify multilingual administrative search against downloaded Natural Earth data."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from qgis.core import QgsApplication
from qgis.PyQt.QtCore import QEventLoop, QTimer
from qgis.PyQt.QtWidgets import QInputDialog
from survey_tools.geo_store import Cache
from survey_tools.geo_catalog import NE, REGIONS


def check(*args):
    pass


def verify(tmp):
    from survey_tools.globe_index import search, resolve
    from survey_tools.globe_data import contacts
    from survey_tools.globe_window import Dialog
    from survey_tools.globe_panels import cached_search

    cache = Cache(tmp, connect=45, read=90)
    for url in (NE, REGIONS):
        with cache.fetch(url, "zip", check) as (_, receipt):
            assert receipt["cache"] == "download"
            print("E2 file", receipt["sha256"], flush=True)
    print("E2 offline verification", flush=True)
    cache.offline = True
    with patch("survey_tools.geo_store.transfer", side_effect=AssertionError("network")):
        data = contacts(cache, check, check)
        print("E2 catalog", len(data[0]), flush=True)
        for country, query, level in [
            ("EGY", "مصر", 0), ("JPN", "日本", 0), ("BRA", "São Paulo", 1),
            ("DEU", "Berlin", 1), ("USA", "California", 1), ("AUS", "New South Wales", 1)
        ]:
            fresh = Cache(tmp, offline=True)
            options = search(fresh, query, check, check)
            hit = next(row for row in options if row[1] == country and row[2] == level)
            restored = resolve(fresh, hit, check, check)[0]
            assert restored["iso"] == country and restored["id"] == hit[3]
            print("E2 result", country, level, query, restored["id"], flush=True)
        d = Dialog(None, True, tmp)
        d.show()
        try:
            d.loaded(data)
            d.filter.setText("California")
            loop = QEventLoop()
            outcomes = []

            def finished(ok):
                outcomes.append(ok)
                if len(outcomes) == 2 or not ok:
                    loop.quit()

            d.settled.connect(finished)
            timer = QTimer()
            timer.setSingleShot(True)
            timer.timeout.connect(loop.quit)
            timer.start(90000)
            with patch.object(QInputDialog, "getItem", side_effect=lambda *a: (a[3][0], True)):
                cached_search(d)
                loop.exec_()
            timer.stop()
            assert outcomes == [True, True], (outcomes, d.info.text())
            assert d.country.currentData() == "USA" and d.level.currentData() == 1
            assert d.highlights()[0]["name"] == "California"
            print("E2 GUI selection passed", flush=True)
        finally:
            d.close()
            d.dispose()


if __name__ == "__main__":
    QgsApplication.setPrefixPath("/usr", True)
    app = QgsApplication([], True)
    app.initQgis()
    try:
        with TemporaryDirectory() as tmp:
            verify(Path(tmp))
    finally:
        app.exitQgis()
