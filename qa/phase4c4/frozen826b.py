"""Host-independent data acceptance under both packaged QGIS runtimes, before live checks."""

import gzip
import hashlib
import json
import tempfile
from pathlib import Path

from qgis.core import Qgis, QgsApplication
from qgis.PyQt.QtCore import QEventLoop, QSettings, QTimer
from regions826b import SAMPLES, verify

from survey_tools.coverage_refresh import commit, ledger
from survey_tools.freshness_panel import Freshness

BASE = Path(__file__).resolve().parents[2] / "docs/phase4/coverage826b"
EXPECTED = "72c09715802b0bb993202d2ad1f6efac39cfe5575b04cd7354aea9c6563cd30c"


def verify_discovery():
    import csv
    from survey_tools.facility_discovery import COUNTRIES, report_url

    with (BASE.parent / "discovery827/mapped.csv").open(encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    assert sorted(r["iso"] for r in rows) == COUNTRIES
    assert all(r["education_report"] == report_url(r["iso"])
               and 0 <= int(r["osm_amenity_school"]) <= int(r["osm_education_features"])
               for r in rows)
    print("F8.2.7-A packaged discovery 195 mapped rows passed", flush=True)


def frozen(root):
    from hospital_d_host import dashboard
    dashboard(root)
    from hospital_c_host import verify_extraction
    verify_extraction()
    verify_discovery()
    verify()
    from hospital_host import hospitals
    hospitals()
    data = gzip.decompress((BASE / "matrix.json.gz").read_bytes())
    assert hashlib.sha256(data).hexdigest() == EXPECTED
    rows = json.loads(data)
    receipts = json.loads((BASE / "sources.json").read_text(encoding="utf8"))[
        "receipts"
    ]
    sources = {(r["url"], r["sha256"]) for r in receipts.values()}
    assert all(
        (r["source_url"], r["sha256"]) in sources
        for r in rows
        if r["value"] is not None
    )
    with ledger(root / "world" / "statistics.sqlite") as db:
        counts = commit(db, rows, lambda: None)
        current = [
            json.loads(r[0])
            for r in db.execute("SELECT payload FROM current ORDER BY id")
        ]
        assert counts["review"] == 36
        assert all(
            r[0] == "unreconciled or stale"
            for r in db.execute("select reason from revisions")
        )
        assert commit(db, rows, lambda: None)["unchanged"] == len(current)
    values = {(r["iso3"], r["area"], r["indicator"]): r["value"] for r in current}
    assert len({k[0] for k in values}) == 195
    assert all((iso, "", "population") in values for iso in SAMPLES)
    assert sum(not area and key == "hospitals" for _, area, key in values) == 71
    assert (
        sum(
            iso == "EGY" and bool(area) and key == "hospitals"
            for iso, area, key in values
        )
        == 27
    )
    assert values["EGY", "Alexandria", "hospitals"] == 137
    assert (
        sum(
            v
            for (c, area, key), v in values.items()
            if c == "JOR" and area and key == "hospitals"
        )
        == 120
    )
    digest = hashlib.sha256(
        json.dumps(current, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()
    print("FROZEN", Qgis.QGIS_VERSION, counts, digest, flush=True)
    assert digest == "a7cfc82305496da9d3087fc122e55a84a13c0b0c91bca74ff2a98702c033b2e8"
    settings = QSettings(str(root / "qa.ini"), QSettings.IniFormat)
    panel = Freshness(None, root, settings)
    panel.cache = root / "empty"
    panel.country.setCurrentIndex(panel.country.findData("EGY"))
    panel.indicator.setCurrentIndex(panel.indicator.findData("hospitals"))
    panel.offline.setChecked(True)

    def wait():
        loop = QEventLoop()
        timer = QTimer()
        timer.timeout.connect(lambda: loop.quit() if panel.job is None else None)
        timer.start(20)
        timeout = QTimer()
        timeout.setSingleShot(True)
        timeout.timeout.connect(loop.quit)
        timeout.start(30000)
        loop.exec()
        assert panel.job is None and panel.table.rowCount() >= 28, panel.notice.text()

    panel.open_status()
    wait()
    panel.buttons[1].click()
    wait()
    assert panel.rows
    assert panel.indicator.findData("facility_counts") >= 0
    panel.schedule_selected.setChecked(True)
    assert panel.schedule_scope() == ("EGY", "hospitals")
    panel.schedule.setCurrentIndex(1)
    panel.tick()
    assert panel.job is None  # offline overrides automatic checks
    panel.offline.setChecked(False)
    from unittest.mock import patch

    with patch(
        "survey_tools.freshness_panel.update", return_value={"changed": 0, "review": 0}
    ) as call:
        panel.tick()
        wait()
        assert call.call_count == 1
        assert call.call_args.args[3:6] == ("EGY", "hospitals", False)
        panel.tick()
        assert panel.job is None
    panel.unload()
    restored = Freshness(None, root, settings)
    assert restored.schedule_scope() == ("EGY", "hospitals")
    restored.unload()
    print("Freshness panel, local ledger and offline country task passed", flush=True)


QgsApplication.setPrefixPath("/usr", True)
app = QgsApplication([], True)
app.initQgis()
try:
    from hospital_r71 import verify as verify_processing
    verify_processing()
    from host_r72 import verify as verify_layout
    verify_layout()
    with tempfile.TemporaryDirectory() as folder:
        frozen(Path(folder))
finally:
    app.exitQgis()
