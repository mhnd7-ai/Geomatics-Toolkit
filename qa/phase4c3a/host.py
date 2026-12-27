"""Exercise the extracted standalone classifier with nullable QGIS attributes."""

import sys
from pathlib import Path

from qgis.core import Qgis, QgsApplication, QgsFeature, QgsVariantUtils, QgsVectorLayer

QgsApplication.setPrefixPath("/usr", True)
app = QgsApplication([], True)
app.initQgis()


def verify():
    from survey_tools import classification

    assert (
        Path(classification.__file__)
        .resolve()
        .is_relative_to(Path(sys.argv[1]).resolve())
    )
    layer = QgsVectorLayer("None?field=score:double", "fixture", "memory")
    assert layer.isValid()
    batch = []
    for value in [None, -4.5, -1.0, 0, 0, 2.75, 8]:
        f = QgsFeature(layer.fields())
        f.setAttributes([value])
        batch.append(f)
    assert layer.dataProvider().addFeatures(batch)[0]
    for method in classification.METHODS:
        values = (
            None if QgsVariantUtils.isNull(f[0]) else f[0] for f in layer.getFeatures()
        )
        kwargs = {"breaks": [0, 3]} if method == "manual" else {}
        result = classification.classify(values, method, 3, **kwargs)
        assert result.missing == 1 and result.invalid == 0
        assert result.valid == sum(result.counts) == 6
        assert result.median == 0 and result.index(8) == result.effective_classes - 1
        if method == "manual":
            assert result.counts == (4, 1, 1)


try:
    verify()
finally:
    app.exitQgis()
print("4C.3-A six methods passed", Qgis.QGIS_VERSION)
