import math

from qgis.PyQt.QtCore import Qt, QMetaType
from qgis.PyQt.QtWidgets import (
    QCheckBox, QDialog, QDialogButtonBox, QFormLayout, QLabel, QMessageBox,
    QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout,
)
from qgis.core import (
    QgsCoordinateTransform, QgsFeature, QgsField, QgsGeometry, Qgis,
    QgsPalLayerSettings, QgsPointXY, QgsProject, QgsVectorLayer, QgsVectorLayerSimpleLabeling,
)
from qgis.gui import QgsMapCanvas, QgsMapLayerComboBox, QgsMapToolEmitPoint, QgsVertexMarker

from .resection import solve


def resection_dialog(parent, tr):
    dialog = QDialog(parent)
    dialog.setWindowTitle(tr("Three-point resection", "التقاطع العكسي بثلاث نقاط"))
    layout = QVBoxLayout(dialog)
    layout.addWidget(QLabel(tr("Enter planar coordinates and clockwise circle readings in decimal degrees.",
                               "أدخل الإحداثيات المستوية وقراءات الدائرة الأفقية مع عقارب الساعة بالدرجات العشرية.")))
    table = QTableWidget(3, 3)
    table.setVerticalHeaderLabels(list("ABC"))
    table.setHorizontalHeaderLabels([tr("Easting", "شرق"), tr("Northing", "شمال"), tr("Direction °", "القراءة °")])
    table.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
    layout.addWidget(table)
    example = QPushButton(tr("Load worked example", "تحميل مثال محلول"))
    def load_example():
        for row, values in enumerate([(1000, 1100, 330), (1100, 1000, 60), (900, 900, 195)]):
            for col, value in enumerate(values):
                table.setItem(row, col, QTableWidgetItem(str(value)))
    example.clicked.connect(load_example)
    layout.addWidget(example)
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    layout.addWidget(buttons)
    while dialog.exec():
        try:
            rows = [[float(table.item(r, c).text()) for c in range(3)] for r in range(3)]
        except (ValueError, AttributeError):
            QMessageBox.warning(dialog, dialog.windowTitle(), tr("Complete all numeric cells.", "أكمل كل الخانات بأرقام."))
            continue
        try:
            station, orientation, order, angles, vectors, checks = solve(rows, tr)
        except ValueError as exc:
            QMessageBox.warning(dialog, dialog.windowTitle(), str(exc))
            continue
        a, b, c = ["ABC"[i] for i in order]
        return [
            tr("1. Subtract the reading to", "1. اطرح قراءة النقطة") + f" {a}   →   {b}: {angles[0]:.6f}°   {c}: {angles[1]:.6f}°",
            tr("2. For each offset (x,y) from the reference, compute K at observed angle θ.",
               "2. لكل إزاحة (x,y) من النقطة المرجعية احسب K باستخدام الزاوية المرصودة θ."),
            "K = (x + y cot θ, y − x cot θ)",
            *(f"K{label} = ({x:.4f}, {y:.4f})" for label, (x, y) in zip((b, c), vectors)),
            tr("3. Take unit n perpendicular to K₁ − K₂. Station = reference + (K₁ · n)n.",
               "3. خذ متجه وحدة n عموديًا على فرق متجهي K. المحطة = المرجع + (K₁ · n)n."),
            f"E = {station[0]:.4f}     N = {station[1]:.4f}",
            tr("4. Add this orientation to each reading for grid azimuth", "4. أضف ثابت التوجيه لكل قراءة لتحصل على السمت الشبكي") + f"   {orientation:.6f}°",
            tr("Largest angular closure", "أكبر فرق عند إعادة حساب الاتجاهات") + f"   {max(map(abs, checks))*3600:.4f}″",
            tr("Three sights provide no independent accuracy check. Verify with a fourth control.",
               "ثلاث رصدات تكفي للحل. للتحقق المستقل من الدقة ارصد نقطة ضبط رابعة."),
        ]


def compare_at_point(first, second, point, crs, tr):
    if first is None or second is None or first.id() == second.id():
        raise ValueError(tr("Select two different DEM layers.", "اختر طبقتي ارتفاعات مختلفتين."))
    samples = []
    for raster in (first, second):
        if not crs.isValid() or not raster.crs().isValid():
            raise ValueError(tr("Missing horizontal CRS.", "نظام الإحداثيات الأفقي غير محدد."))
        location = QgsCoordinateTransform(crs, raster.crs(), QgsProject.instance().transformContext()).transform(point)
        provider = raster.dataProvider()
        value, ok = provider.sample(location, 1)
        if not ok or not math.isfinite(value) or (
            provider.sourceHasNoDataValue(1) and provider.useSourceNoDataValue(1)
            and value == provider.sourceNoDataValue(1)
        ) or any(interval.contains(value) for interval in provider.userNoDataValues(1)):
            raise ValueError(tr("No elevation at this point in", "لا تتوفر قيمة ارتفاع لهذه النقطة في") + " " + raster.name())
        samples.append(value)
    delta = samples[1] - samples[0]
    layer = QgsVectorLayer("Point", tr("Elevation difference", "فرق الارتفاع") + f" ({second.name()} − {first.name()})", "memory")
    layer.setCrs(crs)
    provider = layer.dataProvider()
    provider.addAttributes([QgsField("dem_a", QMetaType.Type.QString), QgsField("dem_b", QMetaType.Type.QString),
                            QgsField("z_a_m", QMetaType.Type.Double), QgsField("z_b_m", QMetaType.Type.Double),
                            QgsField("delta_m", QMetaType.Type.Double)])
    layer.updateFields()
    feature = QgsFeature(layer.fields())
    feature.setGeometry(QgsGeometry.fromPointXY(point))
    feature.setAttributes([first.name(), second.name(), *samples, delta])
    if not provider.addFeatures([feature])[0]:
        raise ValueError(tr("Could not create map point.", "تعذر إنشاء نقطة الخريطة."))
    layer.updateExtents()
    label = QgsPalLayerSettings()
    label.isExpression = True
    label.fieldName = """format_number("delta_m", 2) || ' m'"""
    layer.setLabeling(QgsVectorLayerSimpleLabeling(label))
    layer.setLabelsEnabled(True)
    return layer, samples, delta


def dem_dialog(parent, canvas, tr):
    dialog = QDialog(parent)
    dialog.setWindowTitle(tr("Compare two DEMs", "مقارنة نموذجي ارتفاعات"))
    layout = QVBoxLayout(dialog)
    form = QFormLayout()
    layout.addLayout(form)
    selectors = []
    for name in ("A", "B"):
        selector = QgsMapLayerComboBox()
        selector.setFilters(Qgis.LayerFilter.RasterLayer)
        form.addRow("DEM " + name, selector)
        selectors.append(selector)
    if selectors[1].count() > 1:
        selectors[1].setCurrentIndex(1)
    note = QLabel(tr("Click a location in the current map area. The preview displays DEM A.",
                     "اختر موقعًا داخل نطاق الخريطة الحالي بالنقر عليه. تعرض المعاينة نموذج الارتفاع A."))
    layout.addWidget(note)
    preview = QgsMapCanvas(dialog)
    preview.setMinimumSize(480, 280)
    layout.addWidget(preview)
    crs = canvas.mapSettings().destinationCrs()
    preview.setDestinationCrs(crs)
    preview.setExtent(canvas.extent())
    def refresh():
        raster = selectors[0].currentLayer()
        preview.setLayers([raster] if raster else [])
        preview.refresh()
    selectors[0].layerChanged.connect(refresh)
    refresh()
    tool = QgsMapToolEmitPoint(preview)
    preview.setMapTool(tool)
    marker = QgsVertexMarker(preview)
    marker.hide()
    location = QLabel()
    layout.addWidget(location)
    point = None
    def select(position, button):
        nonlocal point
        if button == Qt.MouseButton.LeftButton:
            point = QgsPointXY(position)
            marker.setCenter(point)
            marker.show()
            location.setText(f"{crs.authid()}   X {point.x():.6f}   Y {point.y():.6f}")
    tool.canvasClicked.connect(select)
    units = QCheckBox(tr("Both elevation bands (band 1) use metres and the same vertical datum.",
                         "ارتفاعات الحزمة الأولى في النموذجين بالمتر وبنفس المرجع الرأسي."))
    layout.addWidget(units)
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    layout.addWidget(buttons)
    while dialog.exec():
        try:
            if point is None or not units.isChecked():
                raise ValueError(tr("Pick a point and confirm the elevation units and datum.",
                                    "حدد نقطة وتأكد من وحدة الارتفاع والمرجع الرأسي."))
            layer, samples, delta = compare_at_point(*(s.currentLayer() for s in selectors), point, crs, tr)
        except ValueError as exc:
            QMessageBox.warning(dialog, dialog.windowTitle(), str(exc))
            continue
        QgsProject.instance().addMapLayer(layer)
        return [f"A = {samples[0]:.3f} m", f"B = {samples[1]:.3f} m", f"B − A = {delta:+.3f} m",
                tr("A labelled point was added to the map.", "أضيفت نقطة موضح عليها فرق الارتفاع على الخريطة.")]
