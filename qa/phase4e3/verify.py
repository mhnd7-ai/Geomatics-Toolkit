"""Synthetic geometric and live Qt canvas regression checks."""
from qgis.core import QgsCoordinateTransform, QgsCoordinateTransformContext, QgsGeometry, QgsPointXY, QgsRectangle
from survey_tools.globe_wrap import capture, compact_extent
from survey_tools.globe_data import record
from survey_tools.geo_import import crs
from survey_tools.globe_window import Dialog


def box(x, y, east, north):
    return QgsGeometry.fromRect(QgsRectangle(x, y, east, north))


def verify(tmp):
    for offset in (-720, -360, 0, 360, 720):
        area = capture(box(178+offset, -10, 182+offset, 10), 4326, None)
        assert abs(area.area()-80) < 1e-7 and area.isGeosValid()
        assert all(area.contains(QgsPointXY(lon, 0)) for lon in (-179, 179))
        assert not area.contains(QgsPointXY(0, 0))
    assert capture(QgsGeometry.fromPointXY(QgsPointXY(181, 3)), 4326, None).asPoint().x() == -179
    ring = box(178, 0, 182, 5).difference(box(179, 1, 181, 2))
    assert abs(capture(ring, 4326, None).area()-18) < 1e-8
    context = QgsCoordinateTransformContext()
    for code, pole in [(3413, 1), (3031, -1)]:
        inverse = QgsCoordinateTransform(crs(code), crs(4326), context)
        forward = QgsCoordinateTransform(crs(4326), crs(code), context)
        cap = capture(box(-200000,-200000,200000,200000), code, inverse)
        assert cap.isGeosValid() and cap.contains(QgsPointXY(10, 89*pole))
        assert not cap.contains(QgsPointXY(10, 70*pole))
        center = forward.transform(QgsPointXY(180, 80*pole))
        x, y = center.x(), center.y()
        g = box(x-70000, y-70000, x+70000, y+70000)
        drawn = capture(g, code, inverse)
        assert drawn.isMultipart() and drawn.constGet().nCoordinates() > 80
        assert all(drawn.contains(QgsPointXY(lon, 80*pole)) for lon in (179, -179))
        assert not drawn.contains(QgsPointXY(0, 80*pole))
        restored = QgsGeometry(drawn)
        assert not int(restored.transform(forward))
        assert abs(restored.area()/g.area()-1) < .0001
    meridian = QgsCoordinateTransform(crs(4326), crs(3832), context).transform(QgsPointXY(180, 0)).x()
    g = capture(box(meridian-50000,-60000,meridian+50000,60000),3832,
                QgsCoordinateTransform(crs(3832), crs(4326), context))
    assert g.isMultipart() and g.isGeosValid() and not g.contains(QgsPointXY(0, 0))
    shapes = [box(-175, 2, -174, 3), box(72, 2, 73, 3)]
    assert compact_extent(shapes, QgsRectangle(-175, 2, 73, 3)).width() == 114
    d = Dialog(None, False, tmp)
    try:
        d.show()
        row = record(shapes[0], "local", "custom", 1, "v", "1", "test")
        original = row["wkb"]
        d.set_entries([row])
        canvas = d.map.canvas
        canvas.setExtent(QgsRectangle(175, -2, 185, 4))
        canvas.setCenter(QgsPointXY(185, 2))
        assert abs(canvas.center().x()+175) < 1e-6, canvas.center()
        assert d.map.layers[0].featureCount() == 3
        d.map.pick(QgsGeometry.fromPointXY(QgsPointXY(185.5, 2.5)))
        assert len(d.highlights()) == 1
        canvas.setCenter(QgsPointXY(-185, 2))
        assert abs(canvas.center().x()-175) < 1e-6
        canvas.setExtent(QgsRectangle(177, 0, 183, 5))
        d.custom.setChecked(True)
        d.by_extent()
        assert len(d.rows) == 1 and d.rows[0]["wkb"] != original
        assert row["wkb"] == original
        assert canvas.mapSettings().destinationCrs().authid() == "EPSG:3832"
        d.map.reset()
        assert canvas.mapSettings().destinationCrs().authid() == "EPSG:4326"
    finally:
        d.close()
        d.dispose()
        d.deleteLater()
