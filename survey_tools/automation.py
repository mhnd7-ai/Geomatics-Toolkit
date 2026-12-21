"""File-only operations for a worker-owned QGIS Processing context."""

import csv
import math
from .publication import publish
from pathlib import Path
from tempfile import TemporaryDirectory

from qgis.core import (
    Qgis,
    QgsVariantUtils,
    QgsApplication,
    QgsCoordinateReferenceSystem,
    QgsFeatureRequest,
    QgsField,
    QgsProcessingFeedback,
    QgsVectorFileWriter,
    QgsVectorLayer,
    QgsWkbTypes,
    edit,
)
from qgis.PyQt.QtCore import QMetaType, Qt

from . import community, operations
from .point_import import survey_layer
from .service_workflow import flag_boundaries, label
from .workflow import OPERATIONS, Operation, _new_file


def crs_check(code, grid):
    crs = QgsCoordinateReferenceSystem.fromEpsgId(code)
    if not crs.isValid() or crs.type() not in (
        Qgis.CrsType.Projected,
        Qgis.CrsType.Geographic2d,
    ):
        raise ValueError("Expected a horizontal EPSG code")
    if grid and (
        crs.type() != Qgis.CrsType.Projected
        or crs.mapUnits() != Qgis.DistanceUnit.Meters
    ):
        raise ValueError("Expected projected metres")


def result(layer, **counts):
    if not layer.isValid() or not layer.crs().isValid():
        raise ValueError("Invalid vector layer")
    return {"layer": layer}, {"features": layer.featureCount(), **counts}


def load_layer(source, name, check):
    if "|" in str(source):
        raise ValueError("Invalid provider path")
    with source.open("rb") as stream:
        header = stream.read(72)
    if not header.startswith(b"SQLite format 3\0") or header[68:72] not in (
        b"GPKG",
        b"GP10",
        b"GP11",
    ):
        raise ValueError("Expected a GeoPackage")
    return result(QgsVectorLayer(f"{source}|layername={name}", name, "ogr"))


def import_xy(source, epsg, check):
    return result(
        operations.import_points(
            source, QgsCoordinateReferenceSystem.fromEpsgId(epsg), label, check
        )
    )


def import_survey(source, epsg, check):
    return result(survey_layer(source, epsg, check))


def validate(layer, check):
    issues = operations.iter_issues(layer, label, check, count_only=True)
    return result(layer, issues=sum(1 for _ in issues))


def attributes(layer, destination, check):
    with _new_file(destination, check) as stream:
        writer = csv.writer(stream)
        coordinates = []
        if QgsWkbTypes.flatType(layer.wkbType()) == Qgis.WkbType.Point:
            coordinates = ["x", "y"]
            if QgsWkbTypes.hasZ(layer.wkbType()):
                coordinates.append("z")
            community.check_new_fields(layer, coordinates, label)
        writer.writerow(layer.fields().names() + coordinates)
        count = 0
        for feature in layer.getFeatures():
            check()
            row = [
                None if QgsVariantUtils.isNull(v) else v for v in feature.attributes()
            ]
            if coordinates:
                geometry = feature.geometry()
                if geometry.isEmpty():
                    raise ValueError("Empty point")
                point = geometry.constGet()
                row.extend([point.x(), point.y()])
                if len(coordinates) == 3:
                    row.append(point.z())
            writer.writerow(row)
            count += 1
        check()
    return {}, {"written": count}


class Host:
    def __init__(self, context, feedback):
        self.context = context
        self.feedback = feedback

    def native(self, name, params):
        # Keep project and Python Processing GUI callbacks out of the worker.
        algorithm = QgsApplication.processingRegistry().createAlgorithmById(name)
        # Native progress is local to this step, not the whole file batch.
        child = QgsProcessingFeedback(False)
        self.feedback.canceled.connect(child.cancel, Qt.DirectConnection)
        try:
            if self.feedback.isCanceled():
                child.cancel()
            outputs, ok = algorithm.run(params, self.context, child)
        finally:
            self.feedback.canceled.disconnect(child.cancel)
        if not ok:
            raise ValueError("Processing failed")
        return {"OUTPUT": self.context.takeResultLayer(outputs["OUTPUT"])}

    def transform(self, layer, epsg, check):
        transformed = self.native(
            "native:reprojectlayer",
            {
                "INPUT": layer,
                "TARGET_CRS": QgsCoordinateReferenceSystem.fromEpsgId(epsg),
                "OUTPUT": "memory:",
            },
        )["OUTPUT"]
        check()
        for feature in transformed.getFeatures():
            check()
            if feature.geometry().isEmpty():
                raise ValueError("Empty transformed geometry")
        return result(transformed)

    def count(self, areas, services, check):
        community.check_new_fields(areas, ["needs_review"], label)
        counted = community.count_services(areas, services, label, self.native)
        check()
        flagged = flag_boundaries(counted, services, self.context, self.feedback)
        return result(counted, review=flagged)

    def indicators(self, layer, population, count, check):
        return result(
            community.indicators(
                layer, population, count, label, self.context.transformContext(), check
            )
        )

    def measure(self, layer, check):
        calculator, polygon = operations.distance_calculator(
            layer, label, self.context.transformContext()
        )
        field = "area_m2" if polygon else "length_m"
        community.check_new_fields(layer, [field], label)
        copy = layer.materialize(QgsFeatureRequest())
        with edit(copy):
            if not copy.addAttribute(QgsField(field, QMetaType.Type.Double)):
                raise ValueError("Cannot add measurement")
            column = copy.fields().indexFromName(field)
            for feature in copy.getFeatures():
                check()
                geometry = feature.geometry()
                if geometry.isEmpty() or not geometry.isGeosValid():
                    raise ValueError("Invalid geometry")
                amount = (
                    calculator.measureArea(geometry)
                    if polygon
                    else calculator.measureLength(geometry)
                )
                if not math.isfinite(amount) or amount <= 0:
                    raise ValueError("Invalid measurement")
                if not copy.changeAttributeValue(feature.id(), column, amount):
                    raise ValueError("Cannot record measurement")
        return result(copy)

    def export(self, layer, destination, check):
        options = QgsVectorFileWriter.SaveVectorOptions()
        options.driverName = "GPKG"
        options.feedback = self.feedback
        options.layerName = "result"
        with TemporaryDirectory(dir=destination.parent) as folder:
            temp = Path(folder) / "result.gpkg"
            code, *_ = QgsVectorFileWriter.writeAsVectorFormatV3(
                layer, str(temp), self.context.transformContext(), options
            )
            check()
            if code != QgsVectorFileWriter.NoError:
                raise ValueError("GeoPackage export failed")
            publish(temp, destination, check)
        return {}, {"written": layer.featureCount()}

    def registry(self):
        from .geo_engine import registry
        from .atlas import atlas
        from .reports import REPORTS, spatial, corners, mapped_comparison
        from .quality import review
        from .diagnostic import diagnose
        from functools import partial

        layer = ("layer",)
        return {
            **OPERATIONS,
            **registry(self),
            **REPORTS,
            "diagnose": Operation(diagnose, dict(source="csv", destination="directory", mode="diagnostic"), ()),
            "export_xlsx": Operation(
                excel_table,
                dict(layer="layer", destination="directory", options="excel_options"),
                (),
            ),
            "corners": Operation(
                corners,
                dict(
                    layer="layer",
                    destination="directory",
                    options="layer_report_options",
                ),
                (),
            ),
            "mapped_comparison": Operation(
                mapped_comparison,
                dict(
                    rows="rows",
                    layer="layer",
                    destination="directory",
                    options="comparison_report_options",
                ),
                (),
            ),
            "service_report": Operation(
                spatial,
                dict(
                    layer="layer",
                    services="layer",
                    destination="directory",
                    options="layer_report_options",
                ),
                (),
            ),
            "inspect_data": Operation(
                partial(review, self, gate=True),
                dict(layer="layer", destination="directory", options="quality_options"),
                layer,
            ),
            "inspect_coverage": Operation(
                partial(review, self, gate=True),
                dict(
                    layer="layer",
                    areas="layer",
                    destination="directory",
                    options="quality_options",
                ),
                layer,
            ),
            "clean": Operation(
                partial(review, self),
                dict(layer="layer", destination="directory", options="quality_options"),
                layer,
            ),
            "atlas": Operation(
                atlas,
                dict(
                    areas="layer",
                    services="layer",
                    name="field",
                    population="field",
                    destination="directory",
                    options="atlas_options",
                ),
                (),
            ),
            "project_xyz": Operation(
                project_xyz, dict(source="csv", epsg="grid"), layer
            ),
            "project_compare": Operation(
                project_compare, OPERATIONS["compare"].parameters, ("rows",)
            ),
            "import_xy": Operation(import_xy, {"source": "csv", "epsg": "crs"}, layer),
            "import_survey": Operation(
                import_survey, {"source": "csv", "epsg": "grid"}, layer
            ),
            "load_layer": Operation(
                load_layer, {"source": "gpkg", "name": "field"}, layer
            ),
            "validate": Operation(validate, {"layer": "layer"}, layer),
            "transform": Operation(
                self.transform, {"layer": "layer", "epsg": "crs"}, layer
            ),
            "measure": Operation(self.measure, {"layer": "layer"}, layer),
            "count_services": Operation(
                self.count, {"areas": "layer", "services": "layer"}, layer
            ),
            "indicators": Operation(
                self.indicators,
                {"layer": "layer", "population": "field", "count": "field"},
                layer,
            ),
            "export_csv": Operation(
                attributes, {"layer": "layer", "destination": "destination"}, ()
            ),
            "export_gpkg": Operation(
                self.export, {"layer": "layer", "destination": "package"}, ()
            ),
        }


def excel_table(layer, destination, options, check):
    """Stream native values and optional point ordinates to a new workbook."""
    from .excel import workbook
    from .pages import collection

    headers = layer.fields().names()
    point = QgsWkbTypes.flatType(layer.wkbType()) == Qgis.WkbType.Point
    z = QgsWkbTypes.hasZ(layer.wkbType())
    if point:
        coords = ["X", "Y"] + (["Z"] if z else [])
        community.check_new_fields(layer, coords, label)
        headers.extend(coords)
    metadata = dict(
        crs=layer.crs().authid(),
        project=options.get("project", ""),
        units=options.get("units", "layer units"),
    )
    with (
        collection(destination, check) as folder,
        workbook(
            folder / "results.xlsx", headers, metadata, options.get("language") == "ar",sheet=options.get("sheet","Results")
        ) as append,
    ):
        count = 0
        for feature in layer.getFeatures():
            check()
            row = [
                None if QgsVariantUtils.isNull(v) else v for v in feature.attributes()
            ]
            if point:
                geometry = feature.geometry()
                if geometry.isEmpty():
                    raise ValueError("Empty point")
                vertex = geometry.constGet()
                row.extend([vertex.x(), vertex.y()])
                if z:
                    row.append(vertex.z())
            append(row)
            count += 1
    return {}, {"written": count}


def project_xyz(source, epsg, check):
    return result(survey_layer(source, epsg, check, preserve_text=True))


def project_compare(check, **params):
    """Reuse the decimal comparator. Reject different spellings of a shared ID."""
    from .workflow import Identifier

    values, counts = OPERATIONS["compare"].execute(check=check, **params)
    padded = {}
    for key in ("reference", "observed"):
        with params[key].open(encoding="utf-8-sig", newline="") as stream:
            for row in csv.DictReader(stream):
                check()
                raw = row["point_number"].strip()
                if raw.startswith("0"):
                    number = int(raw)
                    if number in padded and padded[number] != raw:
                        raise ValueError("Ambiguous leading zeros")
                    padded[number] = raw
    if not padded:
        return values, counts
    for key in ("reference", "observed"):
        with params[key].open(encoding="utf-8-sig", newline="") as stream:
            for row in csv.DictReader(stream):
                check()
                raw = row["point_number"].strip()
                if padded.get(int(raw), raw) != raw:
                    raise ValueError("Inconsistent point identifiers")

    class DisplayRows:
        def __iter__(self):
            for p, status, delta in values["rows"]:
                yield Identifier(padded.get(p.number, p.number)), status, delta

        def __len__(self):
            return len(values["rows"])

    return {"rows": DisplayRows()}, counts
