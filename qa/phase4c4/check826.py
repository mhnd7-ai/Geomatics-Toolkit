"""Exercise the packaged Processing algorithm against regional evidence on six continents."""

import csv
from pathlib import Path


def verify(folder, report):
    with (folder / "gaps.csv").open(encoding="utf-8-sig") as stream:
        assert len({r["iso3"] for r in csv.DictReader(stream)}) == 195
    with (folder / "matrix.csv").open(encoding="utf-8-sig") as stream:
        rows = list(csv.DictReader(stream))
    assert all(r["source_url"] and r["sha256"] for r in rows if r["value"])
    samples = {
        "EGY": "CAPMAS hospitals",
        "IDN": "Kemenkes",
        "FRA": "Eurostat",
        "USA": "CMS records",
        "BRA": "IBGE 6579",
        "AUS": "Geoscience Australia",
        "NGA": "eHealth Africa via HDX",
    }
    observed = {}
    for iso, source in samples.items():
        regional = [r for r in rows if r["iso3"] == iso and r["area"] and r["value"]]
        observed[iso] = len(regional)
        if source in report["receipts"]:
            assert regional, (iso, source)
    print(
        "F8.2.6-A regional rows",
        observed,
        "live failures",
        report["failures"],
        flush=True,
    )
    print("F8.2.6-A indicators", report["coverage"], flush=True)
    assert all(observed.values()), observed


if __name__ == "__main__":
    import json
    import sys
    from tempfile import TemporaryDirectory

    from qgis.core import Qgis, QgsApplication

    QgsApplication.setPrefixPath("/usr", True)
    app = QgsApplication([], True)
    app.initQgis()
    import processing
    from processing.core.Processing import Processing

    from survey_tools.service_workflow import SurveyProvider

    Processing.initialize()
    provider = SurveyProvider()
    assert app.processingRegistry().addProvider(provider)
    try:
        with TemporaryDirectory() as tmp:
            folder = Path(tmp) / "world"
            print(Qgis.QGIS_VERSION, flush=True)
            out = processing.run(
                "surveytools:country_coverage",
                {
                    "OUTPUT": str(folder),
                    "OFFLINE": "--offline" in sys.argv,
                    "REPORTS": "--reports" in sys.argv,
                },
            )
            verify(folder, json.loads(Path(out["JSON"]).read_text()))
    finally:
        app.processingRegistry().removeProvider(provider)
        app.exitQgis()
