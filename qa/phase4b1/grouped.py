"""Exercise group publication, partial failure, retry and one optional live service query."""

import sys, json
from pathlib import Path

sys.path[:0] = [".", "/usr/share/qgis/python/plugins"]
from qgis.core import QgsApplication, QgsGeometry, QgsRectangle
from qgis.PyQt.QtCore import Qt, QTimer, QEventLoop
from survey_tools.globe import SOURCES
from survey_tools.globe_window import Dialog
from survey_tools.globe_data import record
from unittest.mock import patch
from survey_tools import globe_prepare
from survey_tools.globe_panels import designer
from qgis.PyQt.QtWidgets import QApplication


def execute(d, run):
    loop = QEventLoop()
    flags = []

    def done(ok):
        flags.append(ok)
        loop.quit()

    d.settled.connect(done)
    timer = QTimer()
    timer.setSingleShot(True)
    timer.timeout.connect(loop.quit)
    timer.start(300000)
    run()
    if d.job:
        loop.exec_()
    d.settled.disconnect(done)
    assert len(flags) == 1, d.info.text()
    print(flags, d.info.text(), flush=True)
    return flags[0]


def campaign(out):
    d = Dialog(None, False, out / "store")
    d.show()
    d.resize(1160, 725)

    def shot(name, w=d):
        app.processEvents()
        assert w.grab().save(str(out / (name + ".png")))

    rows = [
        record(
            QgsGeometry.fromRect(QgsRectangle(x, 48.85, x + 0.01, 48.86)),
            "local",
            "custom",
            "drawn",
            "1",
            str(i),
            "Sample " + str(i),
        )
        for i, x in enumerate([2.34, 2.36])
    ]
    d.set_entries(rows)
    d.set_rows(rows)
    d.map.fit()
    d.nav.setCurrentIndex(2)
    d.conditions = [
        "AND",
        ["name", "contains", "東京"],
        ["OR", ["year", ">", "2000"], ["year", "missing", ""]],
    ]

    def capture():
        w = QApplication.activeModalWidget()
        shot("filter", w)
        w.reject()

    QTimer.singleShot(0, capture)
    designer(d)
    d.conditions = []
    d.partition.setCurrentIndex(3)
    d.nav.setCurrentIndex(6)
    d.output.setText(str(out / "first"))
    shot("review")
    original = globe_prepare.prepare

    def fault(cache, check, report, rows, o, root):
        if rows[0]["id"] == "0":
            raise OSError("injected storage failure")
        return original(cache, check, report, rows, o, root)

    with patch.object(globe_prepare, "prepare", fault):
        assert not execute(d, d.start.click)
    shot("failure")
    path = out / "first/run/groups.json"
    manifest = json.loads(path.read_bytes())
    assert len(manifest["results"]) == len(manifest["failed"]) == 1
    first = next((out / "first").glob("*/coverage/data.gpkg"))
    saved = first.read_bytes()
    with (
        patch(
            "survey_tools.globe_window.QInputDialog.getItem",
            side_effect=lambda *a: (a[3][0], True),
        ),
        patch.object(d, "confirm", return_value=True),
    ):
        assert execute(d, d.failed_groups)
    assert saved == first.read_bytes()
    assert len(list(out.glob("first-*/*/coverage/data.gpkg"))) == 1
    shot("retry")
    print("Independent group retry preserved previous GeoPackage")
    if "--categories" in sys.argv:
        d.root = Path(sys.argv[sys.argv.index("--categories") + 1])
        d.set_rows(rows)
        d.partition.setCurrentIndex(4)
        d.source.setCurrentIndex(SOURCES.index("reference"))
        for w in d.items():
            w.setCheckState(
                Qt.Checked
                if w.data(Qt.UserRole) in ("airports", "ports")
                else Qt.Unchecked
            )
        d.output.setText(str(out / "by-type"))

        def fail_one(cache, check, progress, rows, options, root):
            if options["categories"] == ["ports"]:
                raise OSError("injected interruption")
            return original(cache, check, progress, rows, options, root)

        with patch.object(globe_prepare, "prepare", fail_one):
            assert not execute(d, d.start.click)
        with (
            patch(
                "survey_tools.globe_window.QInputDialog.getItem",
                side_effect=lambda *a: (a[3][0], True),
            ),
            patch.object(d, "confirm", return_value=True),
        ):
            assert execute(d, d.failed_groups)
        assert d.chosen() == ["ports"]
        assert len(list(out.glob("by-type*/category-*/complete/summary.json"))) == 2
        print("Category retry left the original group untouched")
        shot("categories")
    if "--live" in sys.argv:
        d.offline.setChecked(False)
        d.source.setCurrentIndex(SOURCES.index("overpass"))
        for w in d.items():
            w.setCheckState(
                Qt.Checked if w.data(Qt.UserRole) == "schools" else Qt.Unchecked
            )
        d.output.setText(str(out / "live"))
        d.partition.setCurrentIndex(0)
        print("Overpass", execute(d, d.start.click), d.log[-1])
        shot("overpass")
    d.close()
    d.deleteLater()


if __name__ == "__main__":
    app = QgsApplication([], True)
    app.initQgis()
    root = Path(sys.argv[1])
    root.mkdir()
    campaign(root)
    app.exitQgis()
