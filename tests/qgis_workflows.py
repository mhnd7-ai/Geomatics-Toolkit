"""Integration tests for the plugin dialog and native QGIS processing provider."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from qgis.core import (
    QgsApplication, QgsCoordinateReferenceSystem, QgsFeature, QgsGeometry,
    QgsProject, QgsRectangle, QgsVectorLayer,
)
from qgis.gui import QgsMapCanvas
from qgis.PyQt.QtWidgets import QMainWindow

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), "/usr/share/qgis/python/plugins"]

from processing.core.Processing import Processing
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

    def test_invalid_csv(self):
        source = self.directory / "broken.csv"
        source.write_text("id,x,y\nA,nan,2")
        with self.assertRaisesRegex(ValueError, "line 2"):
            import_points(source, self.crs, self.dialog.t)


if __name__ == "__main__":
    unittest.main(verbosity=2)
