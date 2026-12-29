"""Optional live fixed-edition validation under a disposable QGIS HOME."""
import csv
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from qgis.core import QgsApplication, Qgis

from survey_tools import census_refresh
from survey_tools.geo_store import NetworkError
from survey_tools.source_monitor import key, update, validate


def check():
    pass


def run(root):
    print(Qgis.QGIS_VERSION)
    scopes = [("EGY", 1, 2017), ("BRA", 1, 2022), ("IRL", 1, 2022),
              ("USA", 1, 2020), ("MEX", 2, 2020)]
    for scope in scopes:
        state = update(root, scope, check)
        print(scope, state["status"], state["freshness"])
        if state["active"]:
            where = root/key(scope)/state["active"]
            with (where/"counts.csv").open(encoding="utf8") as stream:
                print(validate(where, scope, check), sum(int(r["official"]) for r in csv.DictReader(stream)))
    with patch.object(census_refresh, "transfer", side_effect=NetworkError("test")):
        state = update(root/"cold", ("BRA", 1, 2022), check)
        print("Simulated discovery outage BRA", state["status"], state["freshness"])
        assert state["status"] == "fixed-only" and state["freshness"] == "unknown"

    original = census_refresh.transfer

    def get(url, *args, **kwargs):
        if url.startswith(census_refresh.SEARCH):
            raise NetworkError("simulated search failure")
        return original(url, *args, **kwargs)

    with patch.object(census_refresh, "transfer", get):
        _, receipt = census_refresh.discover(scopes[0], {}, root, check)
        print("Simulated search failure, actual CAPMAS detail request", receipt)
        assert receipt["latest"] is None and receipt.get("observed") == 2017


if __name__ == "__main__":
    app = QgsApplication([], False)
    app.initQgis()
    try:
        with TemporaryDirectory() as tmp:
            run(Path(tmp))
    finally:
        app.exitQgis()
