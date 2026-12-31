"""Optional QGIS-hosted file outputs. No project or GUI-owned layers."""

from osgeo import ogr, osr
from qgis.core import QgsMarkerSymbol, QgsRuleBasedRenderer, QgsVectorLayer
from qgis.PyQt.QtCore import QRect, Qt
from qgis.PyQt.QtGui import QColor, QFont, QImage, QPainter, QPdfWriter
from qgis.PyQt.QtSvg import QSvgRenderer

from .hospital_locations import LAND

STYLES = [
    ("Unknown / غير متاح", '"hospitals" IS NULL', "#9aabbe"),
    (
        "Older or undated / قديم",
        '"hospitals" IS NOT NULL AND ("old" = 1 OR "observation_year" IS NULL)',
        "#d6800a",
    ),
    ("Recent / حديث", '"old" = 0 AND "observation_year" IS NOT NULL', "#007967"),
]


def vector(rows, stage, check):
    path = stage / "hospitals.gpkg"
    ref = osr.SpatialReference()
    ref.ImportFromEPSG(4326)
    ds = ogr.GetDriverByName("GPKG").CreateDataSource(str(path))
    try:
        layer = ds.CreateLayer("hospitals", ref, ogr.wkbPoint)
        for k in rows[0]:
            dtype = (
                ogr.OFTInteger64
                if k in {"hospitals", "observation_year", "old"}
                else ogr.OFTReal
                if k in {"lon", "lat"}
                else ogr.OFTString
            )
            if layer.CreateField(ogr.FieldDefn(k, dtype)):
                raise ValueError("GeoPackage schema")
        for r in rows:
            check()
            f = ogr.Feature(layer.GetLayerDefn())
            for k, v in r.items():
                if v is not None:
                    f.SetField(k, int(v) if isinstance(v, bool) else v)
            point = ogr.Geometry(ogr.wkbPoint)
            point.AddPoint_2D(r["lon"], r["lat"])
            f.SetGeometry(point)
            if layer.CreateFeature(f):
                raise ValueError("GeoPackage insertion")
            f = None
    finally:
        layer = None
        ds = None
    view = QgsVectorLayer(str(path), "Hospital coverage", "ogr")
    if not view.isValid() or view.featureCount() != len(rows):
        raise ValueError("Invalid GeoPackage")
    root = QgsRuleBasedRenderer.Rule(None)
    for name, condition, color in STYLES:
        symbol = QgsMarkerSymbol.createSimple(
            {"name": "circle", "color": color, "size": "2.5", "outline_color": "white"}
        )
        rule = QgsRuleBasedRenderer.Rule(symbol)
        rule.setFilterExpression(condition)
        rule.setLabel(name)
        root.appendChild(rule)
    view.setRenderer(QgsRuleBasedRenderer(root))
    message, ok = view.saveNamedStyle(str(stage / "hospitals.qml"))
    if not ok:
        raise ValueError(message)
    view = None


def render(data, stage, check):
    rows = data["countries"]
    vector(rows, stage, check)
    image = QImage(2160, 1240, QImage.Format_RGB32)
    image.fill(QColor("#f6faff"))
    painter = QPainter(image)
    try:
        painter.scale(2, 2)
        painter.setFont(QFont("DejaVu Sans", 14))
        painter.setPen(QColor("#102c44"))
        painter.drawText(24, 32, "Hospital data coverage   /   تغطية بيانات المستشفيات")
        painter.translate(0, 43)
        renderer = QSvgRenderer(
            f'<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="540"><path d="{LAND}" fill="#cad9e7"/></svg>'.encode()
        )
        if not renderer.isValid():
            raise ValueError("Invalid map")
        from qgis.PyQt.QtCore import QRectF

        renderer.render(painter, QRectF(0, 0, 1080, 540))
        painter.setPen(QColor("white"))
        for r in rows:
            check()
            i = (
                0
                if r["hospitals"] is None
                else 1
                if r["old"] or not r["observation_year"]
                else 2
            )
            painter.setBrush(QColor(STYLES[i][2]))
            painter.drawEllipse(
                round((180 + r["lon"]) * 3) - 4, round((90 - r["lat"]) * 3) - 4, 8, 8
            )
        painter.setFont(QFont("DejaVu Sans", 10))
        for i, (label, _, color) in enumerate(STYLES):
            painter.setPen(QColor(color))
            painter.drawText(20 + i * 225, 560, label)
        painter.setPen(QColor("#102c44"))
        painter.drawText(
            705, 560, "Natural Earth · label points only · ≤5 years recent"
        )
    finally:
        painter.end()
    if not image.save(str(stage / "coverage.png")):
        raise ValueError("Map write failed")
    path = stage / "hospital.pdf"
    writer = QPdfWriter(str(path))
    writer.setResolution(144)
    p = QPainter(writer)
    try:
        if not p.isActive():
            raise ValueError("PDF open failed")
        p.drawImage(QRect(0, 0, 1080, 620), image)
        p.setFont(QFont("DejaVu Sans", 10))
        p.drawText(
            20, 700, "National records only · نقاط عرض للدول وليست مواقع مستشفيات"
        )
        p.drawText(
            20,
            745,
            "See hospital.csv for sources and definitions. Check redistribution terms.",
        )
        for i, r in enumerate(rows):
            check()
            if i % 32 == 0:
                if not writer.newPage():
                    raise ValueError("PDF page failed")
                p.drawText(
                    20,
                    42,
                    "Country / الدولة                         Hospitals / عدد        Year / سنة        Publisher / المصدر",
                )
            y = 70 + i % 32 * 45
            for x, w, s in [
                (20, 320, r["iso3"] + " " + r["country"]),
                (350, 140, r["hospitals"]),
                (505, 140, r["observation_year"]),
                (660, 420, r["publisher"]),
            ]:
                p.drawText(
                    QRect(x, y, w, 43),
                    Qt.AlignLeft | Qt.TextWordWrap,
                    "—" if s in (None, "") else str(s),
                )
    finally:
        p.end()
    del writer
    with path.open("rb") as f:
        f.seek(-32, 2)
        if b"%%EOF" not in f.read():
            raise ValueError("Incomplete PDF")
