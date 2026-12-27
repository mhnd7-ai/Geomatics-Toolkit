"""QGIS-hosted display and model probes. Run each scale in its own process."""

from world import QgsApplication, sys
import time, resource
from pathlib import Path
from qgis.PyQt.QtCore import QEvent, QStringListModel
from qgis.PyQt.QtGui import QColor, QPalette
from survey_tools.globe import rank
from survey_tools.globe_window import Dialog

app = QgsApplication([], True)
app.initQgis()
screen = app.primaryScreen().availableGeometry()
root = Path(sys.argv[1])
root.mkdir(exist_ok=True, parents=True)
style = sys.argv[2]
if style == "night":
    app.setUITheme("Night Mapping")
if style == "dark":
    p = app.palette()
    for role in [QPalette.Base, QPalette.Window, QPalette.Button]:
        p.setColor(role, QColor("#232833"))
    for role in [QPalette.Text, QPalette.WindowText, QPalette.ButtonText]:
        p.setColor(role, QColor("#ffffff"))
    app.setPalette(p)
times = []
rss = []
for i in range(6):
    start = time.monotonic()
    d = Dialog(None, bool(i % 2))
    d.resize(min(screen.width() - 32, 1090), min(screen.height() - 50, 700))
    d.show()
    app.processEvents()
    times.append(round((time.monotonic() - start) * 1000, 1))
    if i < 2:
        print(
            style,
            list(app.uiThemes()),
            screen.width(),
            screen.height(),
            d.width(),
            d.height(),
            d.minimumSizeHint(),
            flush=True,
        )
        d.grab().save(str(root / f"{screen.width()}-{style}-{i}.png"))
        for n in range(7):
            d.nav.setCurrentIndex(n)
            app.processEvents()
            assert d.next.isVisible() and d.rect().contains(
                d.next.mapTo(d, d.next.rect().center())
            )
    d.close()
    d.deleteLater()
    app.sendPostedEvents(None, QEvent.DeferredDelete)
    rss.append(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
print("Open ms", times, "peak KiB", rss)
if "bench" in sys.argv:
    model = QStringListModel()
    for n in (1000, 10000, 50000, 100000):
        words = [[str(i), "zone" + str(i)] for i in range(n)]
        start = time.monotonic()
        model.setStringList([w[1] for w in words])
        t = time.monotonic()
        hits = rank("zone999", words)
        assert hits[0] == 999
        print(
            n,
            "model ms",
            round((t - start) * 1000, 2),
            "rank ms",
            round((time.monotonic() - t) * 1000, 2),
            resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        )
    del model
app.exitQgis()
