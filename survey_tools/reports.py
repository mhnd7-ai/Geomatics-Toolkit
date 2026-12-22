"""Bounded page buffers for workflow reports. JSON preserves numeric precision."""

import csv
import json
import math
from collections import Counter
from datetime import datetime
from qgis.PyQt.QtGui import QColor, QImageReader
from qgis.core import Qgis, QgsVariantUtils, QgsDistanceArea, QgsWkbTypes
from . import operations
from .pages import INK, ACCENT, PAPER, collection, pdf, paint, text
from .traverse import adjust_traverse
from .workflow import Operation
from .excel import workbook

TITLES = {
    "corners": ("Parcel vertices", "إحداثيات الأركان"),
    "issues": ("Data review", "مراجعة البيانات"),
    "quality": ("Survey data quality", "جودة بيانات المسح"),
    "coordinates": ("Point coordinates", "إحداثيات النقاط"),
    "comparison": ("Repeat survey comparison", "مقارنة الرصد المتكرر"),
    "area": ("Area and perimeter", "المساحة والمحيط"),
    "distance": ("Grid distance and azimuth", "المسافة والسمت الشبكي"),
    "traverse": ("Bowditch adjustment", "ضبط الترافيرس"),
    "population": ("Neighborhood services", "خدمات الأحياء"),
    "batch": ("Batch summary", "ملخص الدفعة"),
    "workflow": ("Workflow execution", "تنفيذ سير العمل"),
}
HEADERS = {
    "corners": "fid part ring vertex x y z",
    "issues": "fid severity category field original proposed reason action token record",
    "quality": "warning",
    "coordinates": "id x y z",
    "comparison": "id status dE_m dN_m dZ_m shift_m",
    "area": "fid area_m2 perimeter_m",
    "distance": "fid segment length_m azimuth_deg",
    "traverse": "from to angle_deg az_deg length_m cE cN raw_E raw_N E N",
    "population": "district population service_count area_km2 pop_km2 svc_10k",
    "batch": "dataset status steps seconds",
    "workflow": "dataset step status seconds error",
}
AR = dict(
    zip(
        "warning id status fid segment district population service_count dataset steps step seconds error".split(),
        "تحذير معرف الحالة المعرف ضلع الحي السكان الخدمات ملف خطوات خطوة ثوان خطأ".split(),
    )
)


def safe_cell(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def document(
    kind, records, destination, options, check, *, finish=None, inserts=(), **context
):
    rtl = options.get("language") == "ar"
    title = TITLES[kind][rtl]
    fields = HEADERS[kind].split()
    meta = {k: v for k, v in options.items() if k != "logo"}
    meta.update(
        context, generated=datetime.now().astimezone().isoformat(timespec="seconds")
    )
    # Keep complete machine-readable lists in JSON. In the workbook each
    # selected feature gets a row instead of overflowing one metadata cell.
    detail = {k: v for k, v in meta.items() if isinstance(v, list)}
    summary_meta = {k: v for k, v in meta.items() if k not in detail}
    summary_meta.update({k + " count": len(v) for k, v in detail.items()})
    logo = None
    if "logo" in options:
        reader = QImageReader(str(options["logo"]), "png".encode())
        if (
            not reader.size().isValid()
            or max(reader.size().width(), reader.size().height()) > 2048
        ):
            raise ValueError("Invalid logo dimensions")
        logo = reader.read()
        if logo.isNull():
            raise ValueError("Invalid logo")
    counts = Counter()
    page = total = 0
    buffer = []
    sample = []
    with (
        collection(destination, check) as folder,
        workbook(folder / "report.xlsx", fields, summary_meta, rtl) as append,
        pdf(folder / "report.pdf", options.get("dpi", 150)) as (writer, painter),
        (folder / "report.csv").open("w", newline="", encoding="utf-8-sig") as stream,
        (folder / "report.json").open("w", encoding="utf8") as data,
    ):
        csvout = csv.writer(stream)
        dump = lambda obj: json.dumps(obj, ensure_ascii=False, allow_nan=False)
        data.write('{"metadata":' + dump(meta) + ',"rows":[')
        csvout.writerow(fields)

        def sheet(p):
            p.fillRect(0, 0, 2100, 300, QColor(INK))
            text(p, 90, 15, 1640, 120, title, 60, "white", True, rtl)
            text(
                p,
                90,
                138,
                1640,
                68,
                "  /  ".join(
                    str(meta[k])
                    for k in ("project", "organization", "surveyor")
                    if k in meta
                ),
                38,
                PAPER,
                False,
                rtl,
            )
            text(
                p,
                90,
                205,
                1640,
                70,
                "   ".join(
                    str(meta[k]) for k in ("generated", "crs", "units") if k in meta
                ),
                33,
                PAPER,
            )
            if logo:
                p.drawImage(1790, 45, logo.scaled(200, 200, 1))
            if not buffer:
                text(
                    p,
                    90,
                    410,
                    1910,
                    110,
                    ("عدد السجلات" if rtl else "Records") + f"   {total:,}",
                    62,
                    ACCENT,
                    True,
                    rtl,
                )
                for i, (status, n) in enumerate(counts.items()):
                    y = 640 + 145 * i
                    p.fillRect(
                        90, y, int(1900 * n / max(total, n, 1)), 90, QColor("#bce9df")
                    )
                    text(p, 110, y, 1850, 90, f"{status}    {n:,}", 44, INK, True, rtl)
                for i, (key, value) in enumerate(context.items()):
                    text(
                        p,
                        90,
                        max(1750, 670 + 145 * len(counts)) + i * 98,
                        1900,
                        95,
                        f"{key}    {value}",
                        40,
                        INK,
                        False,
                        rtl,
                    )
            else:
                display = fields[:8] if kind == "issues" else fields
                w = 1920 // len(display)
                for i, row in enumerate([display] + buffer):
                    y = 385 + 90 * i
                    if i % 2 == 0:
                        p.fillRect(90, y, 1920, 90, QColor(PAPER))
                    for j, v in enumerate(row):
                        x = 90 + (len(display) - 1 - j if rtl else j) * w
                        val = (
                            AR.get(v, v)
                            if rtl and not i
                            else "—"
                            if v is None
                            else (
                                f"{v:.2e}"
                                if len(fields) > 8 and len(f"{v:.9g}") > 9
                                else f"{v:.9g}"
                            )
                            if isinstance(v, float)
                            else str(v)
                        )
                        text(
                            p,
                            x + 6,
                            y,
                            w - 12,
                            90,
                            val,
                            32 if len(fields) < 8 else 24,
                            INK if i else ACCENT,
                            not i,
                            rtl and isinstance(v, str),
                        )
            text(
                p,
                90,
                2780,
                1820,
                98,
                "GEOMATICS   /   " + kind.upper(),
                33,
                ACCENT,
                True,
            )
            text(p, 1880, 2780, 160, 98, page, 38)

        def flush():
            nonlocal page
            check()
            if page and not writer.newPage():
                raise OSError("Cannot add report page")
            page += 1
            paint(painter, sheet, 2100, 2970)
            buffer.clear()

        for row in records:
            check()
            if "status" in fields:
                status = row[fields.index("status")]
                if status not in (
                    "within",
                    "review",
                    "missing",
                    "new",
                    "success",
                    "failed",
                    "cancelled",
                    "skipped",
                ):
                    raise ValueError("Invalid status")
                counts[status] += 1
            if any(isinstance(v, float) and not math.isfinite(v) for v in row):
                raise ValueError("Non-finite report value")
            total += 1
            if not options.get("summary"):
                if len(sample) < 3:
                    sample.append(row)
                append(row)
                csvout.writerow(map(safe_cell, row))
                data.write(
                    ("," if total > 1 else "")
                    + dump(dict(zip(fields, row, strict=True)))
                )
                buffer.append(row[:8] if kind == "issues" else row)
                if len(buffer) == 25:
                    flush()
        if any(detail.values()):
            append.sheet("Map features", ["Role", "Feature ID"])
            for k, ids in detail.items():
                for fid in ids:
                    check()
                    append([k, fid])
        if finish:
            counts.update(finish(folder))
        if buffer:
            flush()
        flush()
        if options.get("maps"):
            from .report_maps import draw

            for layer, caption, overlay in inserts:
                if layer.featureCount() == 0:
                    continue
                check()
                if not writer.newPage():
                    raise OSError("Cannot append map")
                page += 1
                paint(
                    painter,
                    lambda p: draw(
                        p,
                        layer,
                        caption,
                        options,
                        page,
                        check,
                        overlay,
                        (total, fields, sample),
                    ),
                    2100,
                    2970,
                )
        from .geo_credits import credits
        credits(folder,[source for l,_,overlay in inserts for source in (l,overlay) if hasattr(source,"providerType")],check)
        data.write('],"summary":' + dump(dict(records=total, counts=counts)) + "}")
    return {}, dict(records=total, pages=page)


def spatial(layer, destination, options, check, services=None):
    kind = options["type"]
    calculator = QgsDistanceArea()
    calculator.setSourceCrs(layer.crs(), layer.transformContext())
    if kind == "area" and not calculator.setEllipsoid("WGS84"):
        raise ValueError("Missing ellipsoid")
    if kind == "distance" and (
        layer.crs().type() != Qgis.CrsType.Projected
        or layer.crs().mapUnits() != Qgis.DistanceUnit.Meters
    ):
        raise ValueError("Projected metres required")

    def rows():
        if kind == "quality":
            for issue in operations.iter_issues(
                layer,
                lambda en, ar: ar if options.get("language") == "ar" else en,
                check,
            ):
                yield [issue]
            return
        for feature in layer.getFeatures():
            check()
            g = feature.geometry()
            if g.isEmpty() or not g.isGeosValid():
                raise ValueError("Invalid geometry")
            if (
                kind == "coordinates"
                and QgsWkbTypes.flatType(g.wkbType()) == Qgis.WkbType.Point
            ):
                point = g.constGet()
                key = next(
                    (
                        feature[k]
                        for k in ("point_number", "id", "name")
                        if k in layer.fields().names()
                    ),
                    feature.id(),
                )
                yield [
                    None if QgsVariantUtils.isNull(key) else key,
                    point.x(),
                    point.y(),
                    point.z() if point.is3D() else None,
                ]
            elif kind == "area" and g.type() == Qgis.GeometryType.Polygon:
                yield [
                    feature.id(),
                    calculator.measureArea(g),
                    calculator.measurePerimeter(g),
                ]
            elif (
                kind == "distance"
                and QgsWkbTypes.flatType(g.wkbType()) == Qgis.WkbType.LineString
            ):
                line = g.asPolyline()
                for i, (a, b) in enumerate(zip(line, line[1:]), 1):
                    if a == b:
                        raise ValueError("Zero segment")
                    yield [feature.id(), i, a.distance(b), a.azimuth(b) % 360]
            elif kind == "population":
                yield [
                    None if QgsVariantUtils.isNull(feature[k]) else feature[k]
                    for k in HEADERS[kind].split()
                ]
            else:
                raise ValueError("Unexpected report geometry")

    return document(
        kind,
        rows(),
        destination,
        options,
        check,
        inserts=[(layer, TITLES[kind][options.get("language") == "ar"], services)],
        crs=layer.crs().authid(),
    )


def comparison(rows, destination, options, check):
    return document(
        "comparison",
        ([point.number, status, *delta] for point, status, delta in rows),
        destination,
        options,
        check,
        units="m",
    )


def external(source, destination, options, check):
    if source.stat().st_size > 16777216:
        raise ValueError("Report input exceeds 16 MiB")
    data = json.loads(source.read_text(encoding="utf-8-sig"))
    kind = options["type"]
    if kind == "traverse":
        adjusted, error, fe, fn, length = adjust_traverse(**data)
        return document(
            kind,
            (values for _, _, values in adjusted),
            destination,
            options,
            check,
            angular_error_deg=error,
            closure_E_m=fe,
            closure_N_m=fn,
            perimeter_m=length,
        )

    def records():
        for i, item in enumerate(data["files"], 1):
            if kind == "batch":
                yield [
                    i,
                    item["status"],
                    len(item["steps"]),
                    math.fsum(s["duration_s"] for s in item["steps"]),
                ]
            else:
                for step in item["steps"]:
                    yield [
                        i,
                        step["id"],
                        step["status"],
                        step["duration_s"],
                        step["error"],
                    ]

    return document(kind, records(), destination, options, check)


REPORTS = {
    name: Operation(
        fn,
        {
            param: param if param != "source" else "input",
            "destination": "directory",
            "options": name + "_options",
        },
        (),
    )
    for name, fn, param in (
        ("layer_report", spatial, "layer"),
        ("comparison_report", comparison, "rows"),
        ("file_report", external, "source"),
    )
}


def corners(layer, destination, options, check):
    def rows():
        for f in layer.getFeatures():
            check()
            g = f.geometry()
            if g.type() != Qgis.GeometryType.Polygon or not g.isGeosValid():
                raise ValueError("Polygon required")
            for i, point in enumerate(g.vertices()):
                ok, index = g.vertexIdFromVertexNr(i)
                if not ok:
                    raise ValueError("Invalid vertex")
                yield [
                    f.id(),
                    index.part,
                    index.ring,
                    index.vertex,
                    point.x(),
                    point.y(),
                    point.z() if point.is3D() else None,
                ]

    return document(
        "corners",
        rows(),
        destination,
        dict(options, type="corners"),
        check,
        crs=layer.crs().authid(),
    )


def mapped_comparison(layer, rows, destination, options, check):
    from qgis.core import QgsVectorLayer, QgsGeometry, QgsPointXY, QgsFeature

    vectors = QgsVectorLayer("LineString", "Horizontal change", "memory")
    vectors.setCrs(layer.crs())
    shifts = {str(p.number): delta for p, status, delta in rows if delta[3]}
    if shifts:
        for point in layer.getFeatures():
            check()
            move = shifts.get(str(point["point_number"]))
            if move:
                end = point.geometry().asPoint()
                start = QgsPointXY(end.x() - move[0], end.y() - move[1])
                segment = QgsFeature()
                segment.setGeometry(QgsGeometry.fromPolylineXY([start, end]))
                if not vectors.dataProvider().addFeature(segment):
                    raise ValueError("Vector failed")
        vectors.updateExtents()
    flagged = {str(p.number) for p, status, _ in rows if status == "review"}
    highlight = [
        f.id() for f in layer.getFeatures() if str(f["point_number"]) in flagged
    ]
    return document(
        "comparison",
        ([p.number, status, *delta] for p, status, delta in rows),
        destination,
        dict(options, highlight=highlight, label="point_number"),
        check,
        inserts=[(layer, "Review / مراجعة", vectors)],
        units="m",
        crs=layer.crs().authid(),
    )
