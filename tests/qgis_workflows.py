"""Integration tests for the plugin dialog and native QGIS processing provider."""
import csv
import importlib.util
import json
import re
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from qgis.core import (
    QgsApplication, QgsCoordinateReferenceSystem, QgsFeature, QgsField, QgsGeometry,
    QgsProject, QgsRectangle, QgsVectorLayer,
)
from osgeo import gdal, osr
from qgis.core import QgsRasterLayer, QgsPointXY
from qgis.PyQt.QtCore import QMetaType, QTimer, Qt
from qgis.PyQt.QtTest import QTest
from qgis.PyQt.QtWidgets import QApplication, QCheckBox, QPushButton, QDialogButtonBox, QTableWidget, QTableWidgetItem
from qgis.gui import QgsMapCanvas, QgsMapLayerComboBox
from qgis.PyQt.QtWidgets import QMainWindow

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "tests" / "data"
EXPECTED = json.loads((DATA / "expected.json").read_text(encoding="utf-8"))
_spec = importlib.util.spec_from_file_location("make_test_data", ROOT / "scripts" / "make_test_data.py")
datasets = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(datasets)
sys.path[:0] = [str(ROOT), "/usr/share/qgis/python/plugins"]

from processing.core.Processing import Processing
from survey_tools.field_tools import compare_at_point
from survey_tools.plugin import SurveyDialog
from survey_tools.operations import import_points


class Interface:
    def __init__(self):
        self.window = QMainWindow()
        self.canvas = QgsMapCanvas()

    def mainWindow(self):
        return self.window

    def mapCanvas(self):
        return self.canvas

    def activeLayer(self):
        return None


class DialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if QgsApplication.instance() is not None:
            return
        cls.app = QgsApplication([], False)
        cls.app.setPrefixPath("/usr", True)
        cls.app.initQgis()
        Processing.initialize()

    def setUp(self):
        self.project = QgsProject.instance()
        self.crs = QgsCoordinateReferenceSystem("EPSG:4326")
        self.project.setCrs(self.crs)
        self.iface = Interface()
        self.dialog = SurveyDialog(self.iface)
        self.dialog.language.setCurrentIndex(1)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)
        with patch("survey_tools.plugin.QFileDialog.getOpenFileName",
                   return_value=(str(ROOT / "examples/plugin_points.csv"), "")), \
             patch.object(self.dialog, "choose_crs", return_value=self.crs):
            self.assertIn("3", self.dialog.execute()[0])
        self.layer = next(iter(self.project.mapLayers().values()))
        self.dialog.layer.setLayer(self.layer)

    def tearDown(self):
        self.iface.canvas.setLayers([])
        self.project.removeAllMapLayers()

    def test_export_points(self):
        self.dialog.task.setCurrentIndex(1)
        path = self.directory / "points.csv"
        with patch("survey_tools.plugin.QFileDialog.getSaveFileName", return_value=(str(path), "")):
            self.dialog.execute()
        self.assertEqual(path.read_text(encoding="utf-8-sig").splitlines(),
                         (ROOT / "examples/plugin_points.csv").read_text().splitlines())

    def test_null_id_export(self):
        feature = next(self.layer.getFeatures())
        self.assertTrue(self.layer.dataProvider().changeAttributeValues({feature.id(): {0: None}}))
        self.dialog.task.setCurrentIndex(1)
        path = self.directory / "null-id.csv"
        with patch("survey_tools.plugin.QFileDialog.getSaveFileName", return_value=(str(path), "")):
            self.dialog.execute()
        with path.open(encoding="utf-8-sig", newline="") as stream:
            self.assertEqual(next(csv.DictReader(stream))["id"], str(feature.id()))

    def test_reprojection(self):
        self.dialog.task.setCurrentIndex(2)
        target = QgsCoordinateReferenceSystem("EPSG:3857")
        with patch.object(self.dialog, "choose_crs", return_value=target):
            self.dialog.execute()
        layer = next(item for item in self.project.mapLayers().values() if item != self.layer)
        self.assertEqual(layer.crs(), target)
        self.assertAlmostEqual(next(layer.getFeatures()).geometry().asPoint().x(), 3477142.219, delta=0.01)

    def test_measurements(self):
        for kind, wkt, expected in [
            ("LineString", "LINESTRING(0 0,1 0)", 111319.49),
            ("Polygon", "POLYGON((0 0,1 0,1 1,0 1,0 0))", 12308778361.47),
        ]:
            with self.subTest(kind=kind):
                layer = QgsVectorLayer(kind + "?crs=EPSG:4326", kind, "memory")
                feature = QgsFeature()
                feature.setGeometry(QgsGeometry.fromWkt(wkt))
                layer.dataProvider().addFeatures([feature])
                self.project.addMapLayer(layer)
                self.dialog.layer.setLayer(layer)
                self.dialog.task.setCurrentIndex(3)
                value = float(self.dialog.execute()[1].split()[1].replace(",", ""))
                self.assertAlmostEqual(value, expected, delta=0.1)

    def test_inventory(self):
        self.dialog.task.setCurrentIndex(4)
        self.assertEqual(self.dialog.execute(), ["plugin_points   3"])

    def test_map_pdf(self):
        canvas = self.iface.canvas
        canvas.setLayers([self.layer])
        canvas.setDestinationCrs(self.crs)
        canvas.setExtent(QgsRectangle(31.23, 30.04, 31.24, 30.05))
        self.dialog.task.setCurrentIndex(5)
        path = self.directory / "map.pdf"
        with patch("survey_tools.plugin.QFileDialog.getSaveFileName", return_value=(str(path), "")):
            self.dialog.execute()
        self.assertTrue(path.read_bytes().startswith(b"%PDF"))

    def test_duplicate_check_in_both_languages(self):
        self.dialog.task.setCurrentIndex(6)
        self.assertIn("Same XY", self.dialog.execute()[0])
        self.dialog.language.setCurrentIndex(0)
        self.assertIn("تطابق", self.dialog.execute()[0])

    def test_worked_resection(self):
        self.dialog.task.setCurrentIndex(7)
        def enter_example():
            dialog = QApplication.activeModalWidget()
            next(button for button in dialog.findChildren(QPushButton)
                 if button.text() == "Load worked example").click()
            dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.Ok).click()
        QTimer.singleShot(0, enter_example)
        self.assertIn("E = 1000.0000     N = 1000.0000", self.dialog.execute())

    def test_dem_comparison(self):
        layers = []
        for epsg, pixel_size, values in [(4326, 1, (35, -9999)), (3857, 111320, (42, 18))]:
            path = self.directory / f"{epsg}.tif"
            dataset = gdal.GetDriverByName("GTiff").Create(str(path), 2, 1, 1, gdal.GDT_Int16)
            dataset.SetGeoTransform((0, pixel_size, 0, pixel_size, 0, -pixel_size))
            spatial = osr.SpatialReference()
            spatial.ImportFromEPSG(epsg)
            dataset.SetProjection(spatial.ExportToWkt())
            band = dataset.GetRasterBand(1)
            band.SetNoDataValue(-9999)
            band.WriteRaster(0, 0, 2, 1, struct.pack("=2h", *values))
            band = dataset = None
            layers.append(QgsRasterLayer(str(path), str(epsg)))
        point = QgsPointXY(.5, .5)
        layer, values, delta = compare_at_point(*layers, point, self.crs, self.dialog.t)
        self.assertEqual((values, delta), ([35, 42], 7))
        feature = next(layer.getFeatures())
        self.assertEqual(feature["delta_m"], 7)
        self.assertEqual(feature.geometry().asPoint(), point)
        self.assertTrue(layer.labelsEnabled())
        for x in (1.5, 15):
            with self.assertRaisesRegex(ValueError, "No elevation"):
                compare_at_point(*layers, QgsPointXY(x, .5), self.crs, self.dialog.t)

        self.project.addMapLayers(layers)
        self.iface.canvas.setDestinationCrs(self.crs)
        self.iface.canvas.setExtent(QgsRectangle(.45, .45, .55, .55))
        self.dialog.task.setCurrentIndex(8)
        def click_location():
            dialog = QApplication.activeModalWidget()
            for selector, raster in zip(dialog.findChildren(QgsMapLayerComboBox), layers):
                selector.setLayer(raster)
            preview = dialog.findChild(QgsMapCanvas)
            QTest.mouseClick(preview.viewport(), Qt.LeftButton, pos=preview.viewport().rect().center())
            dialog.findChild(QCheckBox).setChecked(True)
            dialog.accept()
        QTimer.singleShot(0, click_location)
        self.assertIn("B − A = +7.000 m", self.dialog.execute())
        self.assertTrue(any(l.labelsEnabled() for l in self.project.mapLayers().values()
                            if isinstance(l, QgsVectorLayer)))

    # ---- reusable datasets (tests/data) with independently derived expectations -------------
    def _dataset_layer(self, filename, geometry, crs):
        layer = QgsVectorLayer(f"{geometry}?crs={crs}", filename, "memory")
        features = []
        with (DATA / filename).open(encoding="utf-8", newline="") as stream:
            for row in csv.DictReader(stream):
                feature = QgsFeature()
                feature.setGeometry(QgsGeometry.fromWkt(row["wkt"]))
                features.append((row["id"], feature))
        layer.dataProvider().addFeatures([f for _, f in features])
        self.project.addMapLayer(layer)
        return layer, [i for i, _ in features]

    def _measured_total(self, layer):
        self.dialog.layer.setLayer(layer)
        self.dialog.task.setCurrentIndex(3)
        lines = self.dialog.execute()
        return float(re.search(r"Total\s+([\d,]+\.\d+)", lines[0]).group(1).replace(",", "")), lines

    def test_measure_lines_and_polygons_match_independent_geodesic_expectations(self):
        for filename, geometry, crs in [("lines_wgs84.csv", "LineString", "EPSG:4326"),
                                        ("lines_utm36.csv", "LineString", "EPSG:32636"),
                                        ("polygons_wgs84.csv", "Polygon", "EPSG:4326"),
                                        ("polygons_utm36.csv", "Polygon", "EPSG:32636")]:
            layer, ids = self._dataset_layer(filename, geometry, crs)
            kind = "lines" if geometry == "LineString" else "polygons"
            for feature, ident in zip(layer.getFeatures(), ids):
                single = QgsVectorLayer(f"{geometry}?crs={crs}", ident, "memory")
                clone = QgsFeature()
                clone.setGeometry(feature.geometry())
                single.dataProvider().addFeatures([clone])
                self.project.addMapLayer(single)
                total, _ = self._measured_total(single)
                want = EXPECTED[kind][f"{filename}:{ident}"]
                with self.subTest(dataset=filename, id=ident):
                    # The report rounds to 0.001; a relative 1e-8 allowance covers the 1.2e10 m2 square.
                    self.assertAlmostEqual(total, want, delta=max(5e-3, want * 1e-8))

    def test_multipart_polygon_total_is_the_sum_of_its_parts(self):
        layer = QgsVectorLayer("MultiPolygon?crs=EPSG:4326", "multi", "memory")
        feature = QgsFeature()
        feature.setGeometry(QgsGeometry.fromWkt(
            "MULTIPOLYGON(((31.230 30.040,31.231 30.040,31.231 30.041,31.230 30.041,31.230 30.040)),"
            "((31.232 30.040,31.233 30.040,31.233 30.041,31.232 30.041,31.232 30.040)))"))
        layer.dataProvider().addFeatures([feature])
        self.project.addMapLayer(layer)
        total, _ = self._measured_total(layer)
        single = EXPECTED["polygons"]["polygons_wgs84.csv:block_cairo"]
        self.assertAlmostEqual(total, 2 * single, delta=0.05)

    def test_measure_rejects_points_and_missing_geometry_types(self):
        self.dialog.layer.setLayer(self.layer)
        self.dialog.task.setCurrentIndex(3)
        with self.assertRaisesRegex(ValueError, "lines or polygons"):
            self.dialog.execute()

    def test_import_dataset_then_reproject_matches_pyproj_expectation(self):
        utm = QgsCoordinateReferenceSystem("EPSG:32636")
        geo_layer = import_points(DATA / "points_wgs84.csv", self.crs, self.dialog.t)
        self.assertEqual(geo_layer.featureCount(), 5)   # BM-05 lies outside zone 36 and has no UTM expectation
        self.project.addMapLayer(geo_layer)
        self.dialog.layer.setLayer(geo_layer)
        self.dialog.task.setCurrentIndex(2)
        with patch.object(self.dialog, "choose_crs", return_value=utm):
            self.dialog.execute()
        moved = next(l for l in self.project.mapLayers().values() if l.crs() == utm)
        by_id = {f["id"]: f.geometry().asPoint() for f in moved.getFeatures()}
        for ident, (east, north) in EXPECTED["points_reprojected"].items():
            with self.subTest(point=ident):
                self.assertAlmostEqual(by_id[ident].x(), east, delta=1e-3)
                self.assertAlmostEqual(by_id[ident].y(), north, delta=1e-3)
        self.assertIn("نقطة-4", by_id)     # Arabic identifiers survive import and reprojection

    def test_utm_dataset_round_trips_through_geographic_and_csv(self):
        utm = QgsCoordinateReferenceSystem("EPSG:32636")
        layer = import_points(DATA / "points_utm36.csv", utm, self.dialog.t)
        self.project.addMapLayer(layer)
        self.dialog.layer.setLayer(layer)
        self.dialog.task.setCurrentIndex(1)
        path = self.directory / "utm.csv"
        with patch("survey_tools.plugin.QFileDialog.getSaveFileName", return_value=(str(path), "")):
            self.dialog.execute()
        self.assertEqual(path.read_text(encoding="utf-8-sig").splitlines()[0], "id,x,y")
        again = import_points(path, utm, self.dialog.t)
        before = {f["id"]: f.geometry().asPoint() for f in layer.getFeatures()}
        after = {f["id"]: f.geometry().asPoint() for f in again.getFeatures()}
        self.assertEqual(before.keys(), after.keys())
        for key in before:
            self.assertAlmostEqual(before[key].x(), after[key].x(), places=6)
            self.assertAlmostEqual(before[key].y(), after[key].y(), places=6)

    # ---- CSV import edge cases ---------------------------------------------------------------
    def _import_text(self, text, crs=None, newline="\n", encoding="utf-8"):
        source = self.directory / "case.csv"
        source.write_bytes(text.replace("\n", newline).encode(encoding))
        return import_points(source, crs or self.crs, self.dialog.t)

    def test_import_accepts_bom_crlf_reordered_columns_scientific_and_quoted_ids(self):
        layer = self._import_text("x,y,id\n1e1,2.5E0,\"A,1\"\n-3,4,B\n", newline="\r\n", encoding="utf-8-sig")
        self.assertEqual(sorted(f["id"] for f in layer.getFeatures()), ["A,1", "B"])
        first = next(layer.getFeatures()).geometry().asPoint()
        self.assertEqual((first.x(), first.y()), (10.0, 2.5))

    def test_import_rejects_malformed_files_with_a_clear_message(self):
        cases = {
            "": "header", "id,x\nA,1\n": "header", "id,x,y,z\nA,1,2,3\n": "header",
            "id,x,x\nA,1,2\n": "header", "id,x,y\n": "Empty", "id,x,y\n,1,2\n": "line 2",
            "id,x,y\n   ,1,2\n": "line 2", "id,x,y\nA,inf,2\n": "line 2", "id,x,y\nA,1,-inf\n": "line 2",
            "id,x,y\nA,nan,2\n": "line 2", "id,x,y\nA,one,2\n": "line 2", "id,x,y\nA,1\n": "line 2",
            "id,x,y\nA,1,2,3\n": "line 2", "id,x,y\nA,1,2\nB,x,3\n": "line 3",
        }
        for text, expected in cases.items():
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, expected):
                self._import_text(text)

    def test_import_rejects_latitudes_beyond_the_poles_only_for_geographic_crs(self):
        with self.assertRaisesRegex(ValueError, "Latitude.*line 2"):
            self._import_text("id,x,y\nA,31.2,91.0\n")
        projected = self._import_text("id,x,y\nA,500000,3991000\n", QgsCoordinateReferenceSystem("EPSG:32636"))
        self.assertEqual(projected.featureCount(), 1)

    def test_import_errors_are_reported_in_arabic_too(self):
        self.dialog.language.setCurrentIndex(0)
        with self.assertRaisesRegex(ValueError, "السطر 2"):
            self._import_text("id,x,y\nA,nan,2\n")
        with self.assertRaisesRegex(ValueError, "خط العرض"):
            self._import_text("id,x,y\nA,1,95\n")

    def test_import_through_the_dialog_reports_errors_instead_of_raising(self):
        source = self.directory / "bad.csv"
        source.write_text("id,x,y\nA,nan,2\n", encoding="utf-8")
        with patch("survey_tools.plugin.QFileDialog.getOpenFileName", return_value=(str(source), "")), \
             patch.object(self.dialog, "choose_crs", return_value=self.crs):
            self.dialog.task.setCurrentIndex(0)
            self.dialog.run()
        self.assertTrue(self.dialog.report.toPlainText().startswith("Error"))
        self.assertIn("line 2", self.dialog.report.toPlainText())

    def test_cancelled_dialogs_do_nothing(self):
        before = len(self.project.mapLayers())
        with patch("survey_tools.plugin.QFileDialog.getOpenFileName", return_value=("", "")):
            self.dialog.task.setCurrentIndex(0)
            self.assertIsNone(self.dialog.execute())
        with patch("survey_tools.plugin.QFileDialog.getSaveFileName", return_value=("", "")):
            for index in (1, 5):
                self.dialog.task.setCurrentIndex(index)
                self.assertIsNone(self.dialog.execute())
        self.assertEqual(len(self.project.mapLayers()), before)

    def test_large_import_is_correct_and_batching_is_not_slower_than_per_point_adds(self):
        import time
        count = 20000
        source = self.directory / "large.csv"
        source.write_text("id,x,y\n" + "".join(f"P{n},{n * 0.001},{n * 0.002}\n" for n in range(count)))
        start = time.perf_counter()
        layer = import_points(source, self.crs, self.dialog.t)
        batched = time.perf_counter() - start
        self.assertEqual(layer.featureCount(), count)
        last = max(layer.getFeatures(), key=lambda f: f.id())
        self.assertEqual(last["id"], f"P{count - 1}")
        self.assertAlmostEqual(last.geometry().asPoint().y(), (count - 1) * 0.002, places=9)
        # Informational baseline: the previous per-point implementation, timed on the same machine.
        legacy = QgsVectorLayer("Point?crs=EPSG:4326", "legacy", "memory")
        legacy.dataProvider().addAttributes([QgsField("id", QMetaType.Type.QString)])
        legacy.updateFields()
        start = time.perf_counter()
        for n in range(2000):
            feature = QgsFeature(legacy.fields())
            feature.setAttributes([f"P{n}"])
            feature.setGeometry(QgsGeometry.fromWkt(f"POINT({n * 0.001} {n * 0.002})"))
            legacy.dataProvider().addFeatures([feature])
        per_point = (time.perf_counter() - start) * (count / 2000)
        print(f"PERF import {count} points: batched {batched:.3f}s; per-point extrapolated {per_point:.3f}s")
        self.assertLess(batched, per_point * 2)

    # ---- export edge cases --------------------------------------------------------------------
    def test_export_rejects_non_point_layers_and_keeps_existing_file_on_failure(self):
        lines = QgsVectorLayer("LineString?crs=EPSG:4326", "lines", "memory")
        multi = QgsVectorLayer("MultiPoint?crs=EPSG:4326", "multi", "memory")
        for layer in (lines, multi):
            self.project.addMapLayer(layer)
            self.dialog.layer.setLayer(layer)
            self.dialog.task.setCurrentIndex(1)
            with patch("survey_tools.plugin.QFileDialog.getSaveFileName",
                       return_value=(str(self.directory / "x.csv"), "")), \
                 self.assertRaisesRegex(ValueError, "single-point"):
                self.dialog.execute()
        points = QgsVectorLayer("Point?crs=EPSG:4326&field=id:string", "pts", "memory")
        good, bare = QgsFeature(points.fields()), QgsFeature(points.fields())
        good.setAttributes(["A"])
        good.setGeometry(QgsGeometry.fromWkt("POINT(31 30)"))
        bare.setAttributes(["C"])                            # a feature with no geometry
        points.dataProvider().addFeatures([good, bare])
        self.project.addMapLayer(points)
        target = self.directory / "keep.csv"
        target.write_text("precious", encoding="utf-8")
        self.dialog.layer.setLayer(points)
        self.dialog.task.setCurrentIndex(1)
        with patch("survey_tools.plugin.QFileDialog.getSaveFileName", return_value=(str(target), "")), \
             self.assertRaisesRegex(ValueError, "Empty geometry"):
            self.dialog.execute()
        self.assertEqual(target.read_text(encoding="utf-8"), "precious")
        self.assertEqual(sorted(p.name for p in self.directory.iterdir()), ["keep.csv"])   # no temp files left

    def test_export_writes_xy_only_for_z_points_and_requires_the_extension(self):
        layer = QgsVectorLayer("PointZ?crs=EPSG:32636&field=id:string", "z", "memory")
        feature = QgsFeature(layer.fields())
        feature.setAttributes(["Z1"])
        feature.setGeometry(QgsGeometry.fromWkt("POINTZ(500000 3300000 123.456)"))
        layer.dataProvider().addFeatures([feature])
        self.project.addMapLayer(layer)
        self.dialog.layer.setLayer(layer)
        self.dialog.task.setCurrentIndex(1)
        target = self.directory / "z.csv"
        with patch("survey_tools.plugin.QFileDialog.getSaveFileName", return_value=(str(target), "")):
            self.dialog.execute()
        self.assertEqual(target.read_text(encoding="utf-8-sig").splitlines(), ["id,x,y", "Z1,500000.0,3300000.0"])
        with patch("survey_tools.plugin.QFileDialog.getSaveFileName",
                   return_value=(str(self.directory / "noext"), "")), \
             self.assertRaisesRegex(ValueError, "extension"):
            self.dialog.execute()

    # ---- inventory, checks, PDF ---------------------------------------------------------------
    def test_inventory_with_no_layers_and_empty_layers_in_both_languages(self):
        self.project.removeAllMapLayers()
        self.dialog.task.setCurrentIndex(4)
        self.assertEqual(self.dialog.execute(), ["No vector layers"])
        self.dialog.language.setCurrentIndex(0)
        self.dialog.task.setCurrentIndex(4)
        self.assertEqual(self.dialog.execute(), ["لا توجد طبقات متجهة"])
        self.project.addMapLayer(QgsVectorLayer("Point?crs=EPSG:4326", "empty", "memory"))
        self.assertEqual(self.dialog.execute(), ["empty   0"])

    def test_check_reports_missing_crs_empty_geometry_and_xy_duplicates_ignoring_z(self):
        layer = QgsVectorLayer("PointZ", "checks", "memory")
        layer.setCrs(QgsCoordinateReferenceSystem())
        features = []
        for wkt in ("POINTZ(1 1 5)", "POINTZ(1 1 9)", "POINTZ(2 2 0)"):
            feature = QgsFeature()
            feature.setGeometry(QgsGeometry.fromWkt(wkt))
            features.append(feature)
        features.append(QgsFeature())                         # empty geometry
        layer.dataProvider().addFeatures(features)
        self.project.addMapLayer(layer)
        self.dialog.layer.setLayer(layer)
        self.dialog.task.setCurrentIndex(6)
        report = "\n".join(self.dialog.execute())
        self.assertIn("Missing layer CRS", report)
        self.assertIn("Same XY as", report)
        self.assertEqual(report.count("Same XY as"), 1)
        self.assertIn("Empty geometry", report)

    def test_check_flags_duplicate_in_the_dataset(self):
        layer = import_points(DATA / "points_wgs84.csv", self.crs, self.dialog.t)
        feature = QgsFeature(layer.fields())
        feature.setAttributes(["DUP"])
        feature.setGeometry(QgsGeometry.fromPointXY(next(layer.getFeatures()).geometry().asPoint()))
        layer.dataProvider().addFeatures([feature])
        self.project.addMapLayer(layer)
        self.dialog.layer.setLayer(layer)
        self.dialog.task.setCurrentIndex(6)
        self.assertEqual(len([l for l in self.dialog.execute() if "Same XY" in l]), 1)

    def test_pdf_requires_extension_and_reports_unwritable_destination(self):
        canvas = self.iface.mapCanvas()
        canvas.setLayers([self.layer])
        canvas.setExtent(QgsRectangle(31.2, 30.0, 31.3, 30.1))
        self.dialog.task.setCurrentIndex(5)
        with patch("survey_tools.plugin.QFileDialog.getSaveFileName",
                   return_value=(str(self.directory / "map.txt"), "")), \
             self.assertRaisesRegex(ValueError, "extension"):
            self.dialog.execute()
        missing = self.directory / "no_such_folder" / "map.pdf"
        with patch("survey_tools.plugin.QFileDialog.getSaveFileName", return_value=(str(missing), "")):
            self.dialog.run()
        self.assertTrue(self.dialog.report.toPlainText().startswith("Error"))
        self.assertFalse(missing.exists())

    def test_pdf_with_layers_has_one_page_and_valid_structure(self):
        canvas = self.iface.mapCanvas()
        canvas.setLayers([self.layer])
        canvas.setDestinationCrs(self.crs)
        canvas.setExtent(QgsRectangle(31.2, 30.0, 31.3, 30.1))
        self.dialog.task.setCurrentIndex(5)
        target = self.directory / "page.pdf"
        with patch("survey_tools.plugin.QFileDialog.getSaveFileName", return_value=(str(target), "")):
            self.dialog.execute()
        blob = target.read_bytes()
        self.assertTrue(blob.startswith(b"%PDF-"))
        self.assertIn(b"%%EOF", blob[-1024:])
        self.assertEqual(len(re.findall(rb"/Type\s*/Page\b", blob)), 1)

    # ---- three-point resection through the dialog --------------------------------------------
    def _drive_resection(self, rows):
        warnings = []

        def fill():
            dialog = QApplication.activeModalWidget()
            table = dialog.findChild(QTableWidget)
            for r, row in enumerate(rows):
                for c, value in enumerate(row):
                    if value is not None:
                        table.setItem(r, c, QTableWidgetItem(str(value)))
            dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Ok).click()

        def warn(parent, title, text):
            warnings.append(text)
            QTimer.singleShot(0, parent.reject)

        self.dialog.task.setCurrentIndex(7)
        with patch("survey_tools.field_tools.QMessageBox.warning", side_effect=warn):
            QTimer.singleShot(0, fill)
            result = self.dialog.execute()
        return result, warnings

    def test_resection_dialog_recovers_a_known_station_and_orientation(self):
        import math
        station, orientation = (500123.456, 3300456.789), 123.4567
        controls = [(500900.0, 3300900.0), (501200.0, 3300000.0), (499800.0, 3300700.0)]
        rows = []
        for x, y in controls:
            bearing = math.degrees(math.atan2(x - station[0], y - station[1]))
            rows.append((x, y, repr((bearing - orientation) % 360)))
        result, warnings = self._drive_resection(rows)
        self.assertEqual(warnings, [])
        line = next(l for l in result if l.startswith("E = "))
        east, north = map(float, re.findall(r"[-\d.]+", line)[:2])
        self.assertAlmostEqual(east, station[0], delta=5e-4)
        self.assertAlmostEqual(north, station[1], delta=5e-4)
        self.assertTrue(any(f"{orientation:.6f}" in l for l in result))

    def test_resection_dialog_accepts_arabic_indic_digits(self):
        rows = [("١٠٠٠", "١١٠٠", "٣٣٠"), ("١١٠٠", "١٠٠٠", "٦٠"), ("٩٠٠", "٩٠٠", "١٩٥")]
        result, warnings = self._drive_resection(rows)
        self.assertEqual(warnings, [])
        self.assertIn("E = 1000.0000     N = 1000.0000", result)

    def test_resection_dialog_reports_bad_input_without_crashing(self):
        good = [(1000, 1100, 330), (1100, 1000, 60), (900, 900, 195)]
        cases = [
            ([row[:2] + (None,) for row in good], "numeric cells"),
            ([(1000, 1100, "nan"), *good[1:]], "finite"),
            ([(0, 0, 10), (50, 0, 20), (100, 0, 30)], "collinear|distinct"),
            ([(1000, 1100, 330), (1100, 1000, 330), (900, 900, 330)], "parallel|Danger|distinct"),
        ]
        for rows, pattern in cases:
            with self.subTest(pattern=pattern):
                result, warnings = self._drive_resection(rows)
                self.assertIsNone(result)
                self.assertEqual(len(warnings), 1)
                self.assertRegex(warnings[0], f"(?i){pattern}")

    # ---- DEM comparison with generated GeoTIFFs -----------------------------------------------
    def _dems(self):
        folder = self.directory / "dems"
        datasets.write_dems(folder)
        layers = {name: QgsRasterLayer(str(folder / name), name.split(".")[0]) for name in datasets.dem_specs()}
        for layer in layers.values():
            self.assertTrue(layer.isValid(), layer.error().summary())
        return layers

    def test_generated_geotiffs_are_valid_for_gdal_and_qgis(self):
        layers = self._dems()
        for name, spec in datasets.dem_specs().items():
            with self.subTest(name=name):
                dataset = gdal.Open(str(self.directory / "dems" / name))
                self.assertEqual((dataset.RasterXSize, dataset.RasterYSize), (len(spec["rows"][0]), len(spec["rows"])))
                self.assertEqual(osr.SpatialReference(wkt=dataset.GetProjection()).GetAuthorityCode(None), str(spec["epsg"]))
                self.assertEqual(dataset.GetGeoTransform(),
                                 (spec["origin"][0], spec["pixel"], 0.0, spec["origin"][1], 0.0, -spec["pixel"]))
                band = dataset.GetRasterBand(1)
                self.assertEqual(band.GetNoDataValue(), spec["nodata"])
                self.assertEqual(layers[name].crs().postgisSrid(), spec["epsg"])
                self.assertEqual(layers[name].dataProvider().bandCount(), 1)

    def test_dem_comparison_matches_exact_expectations_in_same_and_mixed_crs(self):
        layers = self._dems()
        a, b, geo = layers["dem_a_utm36.tif"], layers["dem_b_utm36.tif"], layers["dem_geo_wgs84.tif"]
        cases = EXPECTED["dems"]
        same = cases["same_crs_cell_4_6"]
        _, values, delta = compare_at_point(a, b, QgsPointXY(*same["point"]),
                                            QgsCoordinateReferenceSystem(same["crs"]), self.dialog.t)
        self.assertEqual((values, delta), ([same["a"], same["b"]], same["delta"]))
        cross = cases["cross_crs_geographic_cell_5_4"]
        for map_crs, point in (("EPSG:4326", cross["point"]), ("EPSG:32636", cross["utm_point"])):
            with self.subTest(map_crs=map_crs):
                _, values, delta = compare_at_point(a, b, QgsPointXY(*point), QgsCoordinateReferenceSystem(map_crs),
                                                    self.dialog.t)
                self.assertEqual((values, delta), ([cross["a"], cross["b"]], cross["delta_b_a"]))
                _, values, delta = compare_at_point(a, geo, QgsPointXY(*point), QgsCoordinateReferenceSystem(map_crs),
                                                    self.dialog.t)
                self.assertEqual((values, delta), ([cross["a"], cross["geo"]], cross["delta_geo_a"]))

    def test_dem_comparison_refuses_voids_nan_outside_extent_and_bad_selection(self):
        layers = self._dems()
        a, b, nan = layers["dem_a_utm36.tif"], layers["dem_b_utm36.tif"], layers["dem_nan_utm36.tif"]
        cases = EXPECTED["dems"]
        crs = QgsCoordinateReferenceSystem("EPSG:32636")
        for key, first, second, expected in [("nodata_in_a", a, b, "dem_a_utm36"), ("nodata_in_b", a, b, "dem_b_utm36"),
                                             ("nan_cell", nan, b, "dem_nan_utm36"), ("outside_extent", a, b, "dem_a_utm36")]:
            with self.subTest(case=key), self.assertRaisesRegex(ValueError, "No elevation.*" + expected):
                compare_at_point(first, second, QgsPointXY(*cases[key]["point"]), crs, self.dialog.t)
        point = QgsPointXY(*cases["same_crs_cell_4_6"]["point"])
        with self.assertRaisesRegex(ValueError, "two different"):
            compare_at_point(a, a, point, crs, self.dialog.t)
        with self.assertRaisesRegex(ValueError, "two different"):
            compare_at_point(a, None, point, crs, self.dialog.t)
        with self.assertRaisesRegex(ValueError, "CRS"):
            compare_at_point(a, b, point, QgsCoordinateReferenceSystem(), self.dialog.t)

    def test_dem_dialog_requires_unit_and_datum_confirmation(self):
        layers = self._dems()
        self.project.addMapLayers([layers["dem_a_utm36.tif"], layers["dem_b_utm36.tif"]])
        canvas = self.iface.mapCanvas()
        canvas.setDestinationCrs(QgsCoordinateReferenceSystem("EPSG:32636"))
        canvas.setExtent(layers["dem_a_utm36.tif"].extent())
        warnings = []

        def click_without_confirming():
            dialog = QApplication.activeModalWidget()
            for selector, raster in zip(dialog.findChildren(QgsMapLayerComboBox),
                                        (layers["dem_a_utm36.tif"], layers["dem_b_utm36.tif"])):
                selector.setLayer(raster)
            preview = dialog.findChild(QgsMapCanvas)
            QTest.mouseClick(preview.viewport(), Qt.MouseButton.LeftButton, pos=preview.viewport().rect().center())
            dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Ok).click()

        def warn(parent, title, text):
            warnings.append(text)
            QTimer.singleShot(0, parent.reject)

        self.dialog.task.setCurrentIndex(8)
        with patch("survey_tools.field_tools.QMessageBox.warning", side_effect=warn):
            QTimer.singleShot(0, click_without_confirming)
            self.assertIsNone(self.dialog.execute())
        self.assertEqual(len(warnings), 1)
        self.assertRegex(warnings[0], "confirm the elevation units")

    # ---- bilingual interface and right-to-left layout -----------------------------------------
    def test_both_languages_cover_every_tool_and_set_layout_direction(self):
        for index, direction in ((0, Qt.LayoutDirection.RightToLeft), (1, Qt.LayoutDirection.LeftToRight)):
            self.dialog.language.setCurrentIndex(index)
            self.assertEqual(self.dialog.layoutDirection(), direction)
            self.assertEqual(self.dialog.task.count(), 9)
            texts = [self.dialog.task.itemText(i) for i in range(9)]
            self.assertEqual(len(set(texts)), 9)
            for task in range(9):
                self.dialog.task.setCurrentIndex(task)
                self.assertTrue(self.dialog.hint.text().strip())
            self.assertTrue(self.dialog.button.text().strip())
        self.dialog.language.setCurrentIndex(0)
        self.assertTrue(re.search("[؀-ۿ]", self.dialog.task.itemText(0)))

    def test_language_choice_persists_and_numeric_table_stays_left_to_right(self):
        from qgis.PyQt.QtCore import QSettings
        self.dialog.language.setCurrentIndex(1)
        self.assertEqual(int(QSettings().value("SurveyTools/language")), 1)
        self.assertEqual(SurveyDialog(self.iface).language.currentIndex(), 1)
        self.dialog.language.setCurrentIndex(0)
        seen = []

        def inspect_table():
            dialog = QApplication.activeModalWidget()
            seen.append((dialog.layoutDirection(), dialog.findChild(QTableWidget).layoutDirection()))
            dialog.reject()

        QTimer.singleShot(0, inspect_table)
        self.dialog.task.setCurrentIndex(7)
        self.dialog.execute()
        self.assertEqual(seen, [(Qt.LayoutDirection.RightToLeft, Qt.LayoutDirection.LeftToRight)])

    def test_invalid_csv(self):
        source = self.directory / "broken.csv"
        source.write_text("id,x,y\nA,nan,2")
        with self.assertRaisesRegex(ValueError, "line 2"):
            import_points(source, self.crs, self.dialog.t)


if __name__ == "__main__":
    unittest.main(verbosity=2)
