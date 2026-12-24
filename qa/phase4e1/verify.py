"""E1 tests use constructed geometries. No disputed boundary is asserted as fact."""
from unittest.mock import patch
from qgis.core import QgsGeometry, QgsVectorLayer, QgsFeature, QgsRectangle
from qgis.PyQt.QtWidgets import QInputDialog
from qgis.PyQt.QtCore import QSettings
from survey_tools.globe import key
from survey_tools.globe_data import record, rows
from survey_tools.globe_panels import compare, review_parent
from survey_tools.globe_review import apply_review, decision, split_seam
from survey_tools.geo_store import GeoError
from survey_tools.globe_window import Dialog, PREFIX


def check():
    pass


def rect(a, b):
    return QgsGeometry.fromRect(QgsRectangle(a, 0, b, 1))


def unit(g, name="Old", ident="X", version="v1"):
    return record(g, "local", "FJI", 1, version, ident, name)


def children(parent, shapes):
    layer = QgsVectorLayer("Polygon?crs=EPSG:4326&field=id:string&field=name:string", "c", "memory")
    for i, shape in enumerate(shapes):
        f = QgsFeature(layer.fields())
        f.setAttributes([str(i), "Child"])
        f.setGeometry(shape)
        assert layer.dataProvider().addFeature(f)
    return rows(layer, "local", "FJI", 2, "child-v1", "", check, parent, "id", "name")


def verify(tmp):
    a, b = unit(rect(0, 1)), unit(rect(0, 1), "New", version="v2")
    unchanged = compare([a], [b], check, 100, 0)
    assert "possible rename" in unchanged and "|Δ| 0.000000" in unchanged
    assert "12308." in unchanged
    assert "possible rename" not in compare([a], [dict(b, id="Z")], check)
    shifted = unit(rect(.1, 1.1), "New")
    assert "review /" in compare([a], [shifted], check)
    assert "within /" in compare([a], [shifted], check, 85, 1)
    assert "review /" in compare([a], [unit(rect(0, 1.01))], check, 90, 1)
    assert "ambiguous" in compare([a], [b, unit(rect(.2, .4), ident="Y", version="v2")], check)
    assert "+?" in compare([a], [unit(rect(1, 2))], check)
    seam = QgsGeometry.fromWkt("POLYGON((179 0,-179 0,-179 1,179 1,179 0))")
    split = split_seam(seam)
    assert split.isMultipart() and abs(split.area()-2) < 1e-8
    assert "100.0000%/100.0000%" in compare([unit(seam)], [unit(split)], check)
    p = unit(seam)
    areas = children(p, [rect(179.2, 179.5), rect(-179.8, -179.4), rect(0, 1), rect(178, 179)])
    assert len(areas) == 2 and all(c["share"] == 1 for c in areas)
    disputed = children(a, [rect(.5, 1.5)])[0]
    assert disputed["candidate"] and .49 < disputed["share"] < .51
    for bad in ("", " " * 3, "x" * 301):
        try:
            decision(disputed, a, "accept", bad)
        except GeoError:
            pass
        else:
            raise AssertionError("invalid evidence accepted")
    settings = QSettings()
    path = PREFIX + "parent_reviews"
    previous = settings.value(path)
    settings.remove(path)
    try:
        for action in (0, 1, 2):
            d = Dialog(None, False, tmp)
            try:
                records = d.settings("parent_reviews", {})
                child = apply_review(disputed, a, records)
                if action == 1:
                    assert not child["candidate"]
                    assert child["parent_review"]["evidence"] == "source sheet 5"
                    for changed in (dict(disputed, version="v3"), dict(disputed, wkb=b"changed")):
                        assert "parent_review" not in apply_review(changed, a, records)
                    assert "parent_review" not in apply_review(disputed, dict(a, version="v2"), records)
                d.parents = [a]
                d.set_entries([child])
                d.highlight([child])
                with patch.object(QInputDialog, "getItem", side_effect=lambda *args: (args[3][action], True)), patch.object(
                    QInputDialog, "getText", return_value=("source sheet 5", True)
                ):
                    review_parent(d)
                saved = d.settings("parent_reviews", {})
                if action == 2:
                    assert not saved and d.entries[0]["candidate"]
                else:
                    assert saved[str(key(child))]["status"] == ("accept", "reject")[action]
                    d.include()
                    assert len(d.rows) == (1 if action == 0 else 0)
            finally:
                d.close()
                d.dispose()
                d.deleteLater()
    finally:
        if previous is None:
            settings.remove(path)
        else:
            settings.setValue(path, previous)
