"""Repeat-survey maps and closed traverse adjustment inside QGIS."""
import csv
import math

from qgis.PyQt.QtCore import QMetaType
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout,
    QLabel, QLineEdit, QPlainTextEdit,
)
from qgis.core import (
    Qgis, QgsCategorizedSymbolRenderer, QgsFeature, QgsField, QgsGeometry,
    QgsMarkerSymbol, QgsPointXY, QgsProject, QgsRendererCategory, QgsVectorLayer,
)
from qgis.gui import QgsFileWidget, QgsProjectionSelectionWidget

from .repeat_survey import compare_points
from .traverse import adjust_traverse


def survey_form(parent, hint):
    dialog = QDialog(parent)
    dialog.setLayoutDirection(parent.layoutDirection())
    dialog.setWindowTitle(parent.task.currentText())
    form = QFormLayout(dialog)
    label = QLabel(hint)
    label.setWordWrap(True)
    form.addRow(label)
    crs = QgsProjectionSelectionWidget()
    crs.setCrs(QgsProject.instance().crs())
    form.addRow(parent.t("Projected CRS (metres)", "نظام الإحداثيات المسقط بالمتر"), crs)
    return dialog, form, crs


def accepted(dialog, form):
    buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    form.addRow(buttons)
    return dialog.exec_()


def output_layer(kind, name, crs, fields, t):
    if crs.type() != Qgis.CrsType.Projected or crs.mapUnits() != Qgis.DistanceUnit.Meters:
        raise ValueError(t("Select a projected CRS in metres.", "اختر نظام إحداثيات مسقطًا بالمتر."))
    layer = QgsVectorLayer(kind, name, "memory")
    layer.setCrs(crs)
    if not layer.dataProvider().addAttributes([QgsField(key, typ) for key, typ in fields]):
        raise ValueError(t("Cannot create output fields.", "تعذّر إنشاء حقول الطبقة."))
    layer.updateFields()
    return layer


def add_feature(layer, geometry, attributes):
    feature = QgsFeature(layer.fields())
    feature.setGeometry(geometry)
    feature.setAttributes(list(attributes))
    if not layer.dataProvider().addFeatures([feature])[0]:
        raise ValueError("Could not create output feature.")


def publish(layer):
    layer.updateExtents()
    QgsProject.instance().addMapLayer(layer)


def compare_dialog(parent, t):
    dialog, form, picker = survey_form(parent, t(
        "Both CSVs must use the same projected CRS, vertical datum and metre units.",
        "لازم الملفين يكونوا بنفس نظام الإحداثيات المسقط ومرجع المناسيب، والوحدات بالمتر."))
    paths = []
    for label in (t("Earlier survey CSV", "ملف الرفعة القديمة"), t("Later survey CSV", "ملف الرفعة الجديدة")):
        widget = QgsFileWidget()
        widget.setFilter("CSV (*.csv)")
        form.addRow(label, widget)
        paths.append(widget)
    tolerances = []
    for label, default in ((t("Horizontal tolerance (m)", "السماح الأفقي (م)"), .03),
                           (t("Vertical tolerance (m)", "السماح الرأسي (م)"), .02)):
        spin = QDoubleSpinBox()
        spin.setDecimals(6)
        spin.setRange(0, 1e9)
        spin.setValue(default)
        form.addRow(label, spin)
        tolerances.append(spin)
    if not accepted(dialog, form):
        return
    layer = output_layer("Point", parent.task.currentText(), picker.crs(), [
        ("point_number", QMetaType.Type.Int), ("status", QMetaType.Type.QString),
        *((key, QMetaType.Type.Double) for key in ("delta_e_m", "delta_n_m", "delta_z_m", "horizontal_m"))
    ], t)
    counts = dict.fromkeys(("within", "review", "new", "missing"), 0)
    for point, status, changes in compare_points(*(p.filePath() for p in paths), *(s.value() for s in tolerances)):
        geom = QgsGeometry.fromPointXY(QgsPointXY(point.easting, point.northing))
        add_feature(layer, geom, (point.number, status, *changes))
        counts[status] += 1
    categories, lines = [], []
    for key, label, colour in [
        ("within", t("Within tolerance", "ضمن السماح"), "#27804d"),
        ("review", t("Exceeds tolerance", "تجاوز السماح"), "#cb342d"),
        ("new", t("New", "جديدة"), "#2272bb"),
        ("missing", t("Missing", "مفقودة"), "#777777"),
    ]:
        symbol = QgsMarkerSymbol.createSimple({})
        symbol.setColor(QColor(colour))
        categories.append(QgsRendererCategory(key, symbol, label))
        lines.append(f"{label}: {counts[key]}")
    layer.setRenderer(QgsCategorizedSymbolRenderer("status", categories))
    publish(layer)
    return lines


def traverse_dialog(parent, t):
    dialog, form, picker = survey_form(parent, t(
        "Enter the start and the first leg grid azimuth clockwise from north (decimal degrees).",
        "أدخل إحداثيات البداية وسمت الضلع الأول من الشمال الشبكي مع عقارب الساعة بالدرجات العشرية."))
    start = []
    for label in (t("Start easting (m)", "شرقيات البداية (م)"), t("Start northing (m)", "شماليات البداية (م)"),
                  t("First azimuth (°)", "سمت الضلع الأول (°)")):
        edit = QLineEdit()
        form.addRow(label, edit)
        start.append(edit)
    direction = QComboBox()
    direction.addItems([t("Clockwise", "مع عقارب الساعة"), t("Counterclockwise", "عكس عقارب الساعة")])
    form.addRow(t("Loop direction", "اتجاه السير"), direction)
    observations = QPlainTextEdit()
    observations.setPlaceholderText("A,90,100\nB,90,100\nC,90,100\nD,90,100")
    form.addRow(t("One row per station: name, interior angle (°), outgoing distance (m)",
                  "سطر لكل محطة: الاسم، الزاوية الداخلية (°)، طول الضلع التالي (م)"), observations)
    if not accepted(dialog, form):
        return
    legs = []
    for i, row in enumerate(csv.reader(observations.toPlainText().splitlines()), 1):
        if not row:
            continue
        try:
            name, angle, length = row
            legs.append((name.strip(), float(angle), float(length)))
        except ValueError:
            raise ValueError(t("Invalid station row", "سطر محطة غير صالح") + f" {i}") from None
    rows, error, fe, fn, perimeter = adjust_traverse(*(float(w.text()) for w in start), legs,
                                                     clockwise=direction.currentIndex() == 0)
    fields = [("from_id", QMetaType.Type.QString), ("to_id", QMetaType.Type.QString)]
    fields.extend((key, QMetaType.Type.Double) for key in (
        "angle_adj", "azimuth", "length_m", "corr_e", "corr_n", "raw_end_e", "raw_end_n", "adj_end_e", "adj_end_n"))
    layer = output_layer("LineString", parent.task.currentText(), picker.crs(), fields, t)
    for begin, end, attrs in rows:
        geom = QgsGeometry.fromPolylineXY([QgsPointXY(*begin), QgsPointXY(*end)])
        add_feature(layer, geom, attrs)
    publish(layer)
    return [
        t("Angular misclosure (°)", "خطأ القفل الزاوي (°)") + f" = {error:.8g}",
        t("Linear misclosure after angle adjustment (m)", "خطأ القفل الخطي بعد ضبط الزوايا (م)") +
        f" = {math.hypot(fe, fn):.8g}  (ΔE={fe:.8g}, ΔN={fn:.8g})",
        t("Perimeter (m)", "المحيط (م)") + f" = {perimeter:.8g}",
        t("Open the output attribute table for raw and adjusted end coordinates.",
          "افتح جدول صفات طبقة الأضلاع لمراجعة إحداثيات نهاية كل ضلع قبل الضبط وبعده."),
    ]
