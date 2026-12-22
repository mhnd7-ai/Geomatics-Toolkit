"""Private canvas and capture tools. Analytical WKB never comes from display shapes."""

from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QComboBox,
    QPushButton,
    QLabel,
    QCheckBox,
)
from qgis.core import (
    QgsFeatureRequest,
    QgsRectangle,
    QgsPointXY,
    QgsGeometry,
    QgsVectorLayer,
    QgsFeature,
    QgsFillSymbol,
    QgsPalLayerSettings,
    QgsVectorLayerSimpleLabeling,
)
from qgis.gui import QgsMapCanvas, QgsMapTool, QgsMapToolPan, QgsRubberBand
from .geo_import import crs
from .globe_data import geom
from .globe import key


def button(title, fn):
    b = QPushButton(title)
    b.setToolTip(title)
    b.setAutoDefault(False)
    b.clicked.connect(lambda: fn())
    return b


class Capture(QgsMapTool):
    def __init__(self, panel):
        super().__init__(panel.canvas)
        self.panel = panel
        self.band = QgsRubberBand(panel.canvas)
        self.band.setColor(QColor("#e97323"))
        self.band.setWidth(2)
        self.clear()

    def clear(self):
        self.path = []
        self.band.reset()

    def canvasPressEvent(self, e):
        p = QgsPointXY(e.mapPoint())
        mode = self.panel.mode.currentIndex()
        if mode == 1:
            self.panel.pick(
                QgsGeometry.fromPointXY(p), bool(e.modifiers() & Qt.ControlModifier)
            )
            return
        if mode == 3 and e.button() == Qt.RightButton:
            self.finish()
            return
        if mode != 3:
            self.clear()
        self.path.append(p)
        self.band.addPoint(p)

    def canvasMoveEvent(self, e):
        p = QgsPointXY(e.mapPoint())
        self.panel.position(p)
        if not self.path:
            return
        if self.panel.mode.currentIndex() == 4:
            self.path.append(p)
            self.band.addPoint(p)
        else:
            self.band.movePoint(p)

    def canvasReleaseEvent(self, e):
        mode = self.panel.mode.currentIndex()
        if self.path and mode in (2, 4):
            p = QgsPointXY(e.mapPoint())
            if mode == 2:
                g = QgsGeometry.fromRect(QgsRectangle(self.path[0], p))
                self.clear()
                self.panel.pick(g, False)
            else:
                self.finish()

    def finish(self):
        points = self.path
        self.clear()
        if len(points) >= 3:
            self.panel.pick(QgsGeometry.fromPolygonXY([points + [points[0]]]), False)
        else:
            self.panel.error()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.clear()


class Preview(QWidget):
    def __init__(self, t, pick, error):
        super().__init__()
        self.pick = pick
        self.error = error
        self.records = []
        self.selected = []
        self.extra = []
        root = QVBoxLayout(self)
        top = QHBoxLayout()
        root.addLayout(top)
        self.mode = QComboBox()
        self.mode.addItems(
            t(
                ["Pan", "Pick", "Rectangle", "Polygon", "Freehand"],
                ["تحريك", "تحديد", "مستطيل", "مضلع", "رسم حر"],
            )
        )
        self.mode.setToolTip(
            t(
                "Ctrl-click to add. Right-click to finish a polygon. Esc clears drawing.",
                "اضغط Ctrl للإضافة، كليك يمين لإنهاء المضلع و Esc لإلغاء الرسم",
            )
        )
        top.addWidget(self.mode)
        self.canvas = QgsMapCanvas()
        self.canvas.setMinimumSize(160, 140)
        self.canvas.setCanvasColor(QColor("#dfeef1"))
        self.canvas.setDestinationCrs(crs(4326))
        self.pan = QgsMapToolPan(self.canvas)
        self.capture = Capture(self)
        self.canvas.setMapTool(self.pan)
        self.mode.currentIndexChanged.connect(self.change)
        for title, fn in [
            ("+", self.canvas.zoomIn),
            ("−", self.canvas.zoomOut),
            (t("World", "العالم"), self.reset),
            (t("Fit", "توسيط"), self.fit),
        ]:
            b = button(title, fn)
            b.setMaximumWidth(82)
            top.addWidget(b)
        root.addWidget(self.canvas, 1)
        self.info = QLabel()
        root.addWidget(self.info)
        self.status = QLabel(
            t(
                "Blue · available     Orange · selected     Red · invalid     Violet · candidate",
                "أزرق · متاح     برتقالي · محدد     أحمر · غير صالح     بنفسجي · مرشح",
            )
        )
        self.status.setWordWrap(True)
        root.addWidget(self.status)
        options = QHBoxLayout()
        root.addLayout(options)
        self.labels = QCheckBox(t("Labels", "الأسماء"))
        self.visible = QCheckBox(t("Boundaries", "الحدود"))
        self.visible.setChecked(True)
        self.features = QCheckBox(t("Features", "المعالم"))
        self.features.setChecked(True)
        for w in (self.labels, self.visible, self.features):
            options.addWidget(w)
            w.toggled.connect(self.paint_layers)
        self.hover = QgsRubberBand(self.canvas)
        self.hover.setColor(QColor(10, 210, 140, 90))
        self.hover.setWidth(2)
        self.canvas.xyCoordinates.connect(self.pointed)
        self.canvas.scaleChanged.connect(lambda _: self.position())
        self.reset()

    def pointed(self, p):
        self.position(p)
        self.hover.reset()
        self.canvas.setToolTip("")
        if self.mode.currentIndex() != 1:
            return
        box = QgsRectangle(p, p)
        box.grow(self.canvas.mapUnitsPerPixel())
        for layer in self.layers:
            for f in layer.getFeatures(QgsFeatureRequest().setFilterRect(box)):
                if f.geometry().contains(p):
                    self.hover.setToGeometry(f.geometry(), layer)
                    from html import escape

                    self.canvas.setToolTip(escape(str(f["label"])))
                    return

    def reset(self):
        self.canvas.setExtent(QgsRectangle(-180, -90, 180, 90))
        self.canvas.refresh()

    def change(self, index):
        self.hover.reset()
        self.capture.clear()
        self.canvas.setMapTool(self.capture if index else self.pan)

    def position(self, p=None):
        self.info.setText(
            f"EPSG:4326    1:{self.canvas.scale():,.0f}   "
            + (f"{p.x():.4f}, {p.y():.4f}" if p else "")
        )

    def fit(self):
        rect = QgsRectangle()
        rect.setNull()
        for r in self.selected or self.records:
            rect.combineExtentWith(geom(r).boundingBox())
        if not rect.isEmpty():
            rect.scale(1.12)
            self.canvas.setExtent(rect)
            self.canvas.refresh()

    def display(self, rows, selected):
        self.records = rows
        self.selected = selected
        self.paint_layers()

    def paint_layers(self):
        self.hover.reset()
        layers = []
        active = {key(r) for r in self.selected}
        sets = {i: [] for i in range(4)}
        for r in self.selected + [x for x in self.records if key(x) not in active]:
            group = (
                0
                if r["invalid"]
                else 1
                if key(r) in active
                else 2
                if r["candidate"]
                else 3
            )
            g = geom(r)
            if g.constGet().nCoordinates() > 1500:
                simple = g.simplify(g.boundingBox().width() / 1200)
                if not simple.isEmpty() and simple.type() == 2:
                    g = simple
            sets[group].append(
                (
                    g,
                    r.get("ar")
                    if self.layoutDirection() == Qt.RightToLeft and r.get("ar")
                    else r["name"],
                )
            )
        if self.visible.isChecked():
            for i, color in enumerate(["#db4758", "#ed8c24", "#9257ae", "#337c94"]):
                if not sets[i]:
                    continue
                layer = QgsVectorLayer(
                    "MultiPolygon?crs=EPSG:4326&field=label:string(0)",
                    "Preview",
                    "memory",
                )
                symbol = QgsFillSymbol.createSimple(
                    dict(color=color, outline_color=color, outline_width="0.32")
                )
                symbol.setOpacity(0.72 if i == 1 else 0.45)
                layer.renderer().setSymbol(symbol)
                fs = []
                for g, label in sets[i]:
                    g.convertToMultiType()
                    f = QgsFeature(layer.fields())
                    f.setGeometry(g)
                    f.setAttributes([label])
                    fs.append(f)
                layer.dataProvider().addFeatures(fs)
                layer.dataProvider().createSpatialIndex()
                layer.updateExtents()
                if self.labels.isChecked():
                    s = QgsPalLayerSettings()
                    s.fieldName = "label"
                    layer.setLabeling(QgsVectorLayerSimpleLabeling(s))
                    layer.setLabelsEnabled(True)
                layers.append(layer)
        self.canvas.stopRendering()
        self.canvas.setLayers(
            (self.extra if self.features.isChecked() else []) + layers
        )
        self.layers = layers
        self.canvas.refresh()

    def release(self):
        self.canvas.stopRendering()
        self.canvas.setLayers([])
        self.layers = []
        self.extra = []
        self.capture.clear()
