import time
from unittest.mock import patch
from qgis.core import QgsApplication
from qgis.PyQt.QtCore import QSettings
from survey_tools import census_recovery as recovery
from survey_tools.geo_store import NetworkError
from survey_tools.health_panel import HealthPanel
from survey_tools.source_monitor import EDITIONS, key, read_state, update, validate


def verify(tmp):
    scope = ("BRA",1,2022)
    root = tmp/"monitor"
    folder = root/key(scope)
    panel = HealthPanel(None,root,QSettings(str(tmp/"monitor.ini"),QSettings.IniFormat))
    original = recovery.transfer

    def broken(url,*args,**kwargs):
        if url==EDITIONS[scope][1]:
            raise NetworkError("Simulated outage")
        return original(url,*args,**kwargs)

    try:
        panel.tick()
        assert panel.job is None and panel.timer.isActive()
        panel.table.cellWidget(panel.scopes.index(scope),5).setCurrentIndex(1)
        with patch.object(recovery,"transfer",broken):
            panel.tick()
            deadline = time.monotonic()+150
            while panel.job and time.monotonic()<deadline:
                QgsApplication.processEvents()
                time.sleep(.02)
            assert panel.job is None
        first = read_state(folder)
        assert first["status"]=="alternative" and first["regions"]==27,first
        panel.tick()
        assert panel.job is None
    finally:
        panel.unload()
    second = update(root,scope,lambda:None)
    assert second["active"]!=first["active"] and second["regions"]==27
    (folder/second["active"]/"counts.csv").write_bytes(b"broken")
    with patch("survey_tools.source_monitor.discover",side_effect=ValueError("schema changed")):
        restored = update(root,scope,lambda:None)
        assert restored["status"]=="restored" and restored["fault"]=="contract"
        assert restored["active"]==first["active"]
        assert validate(folder/restored["active"],scope,lambda:None)==(2022,27)
        assert update(tmp/"empty",scope,lambda:None)["status"]=="failed"
    with patch("survey_tools.source_monitor.discover",return_value=(scope,dict(latest=None,observed=2025))):
        with patch.object(recovery,"transfer",side_effect=NetworkError("offline")):
            fixed = update(tmp/"fixed",scope,lambda:None)
            assert fixed["status"]=="fixed-only" and fixed["year"]==2022 and fixed["signal"]==2025
    print("F7.5 scheduled IBGE alternate 27 areas, corruption + schema rollback OK",flush=True)
