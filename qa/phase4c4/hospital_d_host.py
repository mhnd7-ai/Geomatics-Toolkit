"""Run inside packaged QGIS. No network, project changes or synthetic national values."""

import json
from pathlib import Path
from unittest.mock import patch

from qgis.core import (
    Qgis,
    QgsProcessingContext,
    QgsProcessingFeedback,
    QgsVariantUtils,
    QgsVectorLayer,
)

from survey_tools.hospital_algorithm import HospitalDashboard


def dashboard(root):
    inputs = Path(__file__).resolve().parents[2] / "docs/phase4/hospitalC/matrix"
    state = root / "d-state"
    state.mkdir()
    out = root / "d-report"
    a = HospitalDashboard()
    a.initAlgorithm()
    params = {
        "INPUT": str(inputs / "hospital_matrix.json"),
        "STATE": str(state),
        "OUTPUT": str(out),
    }
    with patch(
        "survey_tools.geo_store.transfer", side_effect=AssertionError("No network")
    ):
        result, ok = a.run(params, QgsProcessingContext(), QgsProcessingFeedback())
    assert ok and result["OUTPUT"] == str(out)
    data = json.loads((out / "hospital.json").read_bytes())
    expected = {
        r["iso3"]: r["hospitals"]
        for r in json.loads((inputs / "hospital_matrix.json").read_bytes())
    }
    layer = QgsVectorLayer(str(out / "hospitals.gpkg"), "review", "ogr")
    assert (
        layer.isValid()
        and layer.featureCount() == len(expected) == 195
        and layer.crs().authid() == "EPSG:4326"
    )
    for f in layer.getFeatures():
        assert not f.geometry().isEmpty()
        n = expected[f["iso3"]]
        assert (
            QgsVariantUtils.isNull(f["hospitals"]) if n == "" else n == f["hospitals"]
        )
    assert layer.loadNamedStyle(str(out / "hospitals.qml"))[1]
    assert len(layer.renderer().rootRule().children()) == 3
    assert (out / "coverage.png").read_bytes().startswith(b"\x89PNG")
    assert (out / "hospital.pdf").read_bytes().startswith(b"%PDF")
    egypt = {r["area"]: r["value"] for r in data["regional"] if r["iso3"] == "EGY"}
    assert (
        len(egypt) == 27
        and sum(egypt.values()) == 1830
        and egypt["Alexandria"] == 137
        and egypt["Cairo"] == 371
    )
    print(
        "Hospital-D",
        Qgis.QGIS_VERSION,
        "195 country points, 27 governorates, PDF PNG QML GPKG offline passed",
        flush=True,
    )
