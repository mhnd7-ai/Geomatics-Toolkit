"""Run via qgis --code in a fresh test profile containing the release ZIP."""
import os
import sys
import traceback
import runpy
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from qgis import utils
from qgis.core import QgsApplication, QgsProject, QgsPrintLayout, QgsVectorLayer, QgsFeature, QgsGeometry
from qgis.PyQt.QtCore import QTimer
from qgis.PyQt.QtWidgets import QApplication, QDialog

def probe():
    root = Path(os.environ["QA_ROOT"])
    evidence = Path(os.environ["QA_EVIDENCE"])
    sys.path.append(str(root))
    sys.path.append(str(root / "tests"))
    from qgis.PyQt.QtCore import QThreadPool
    from qgis.core import Qgis
    import threading
    project = QgsProject.instance()
    def trace_tasks(stage):
        if not os.environ.get("QA_TRACE_TASKS"):
            return
        from qgis.PyQt import sip
        manager = QgsApplication.taskManager()
        tasks = [(t.metaObject().className(), hex(sip.unwrapinstance(t)), int(t.status()))
                 for t in manager.activeTasks()]
        print("DESKTOP_TASKS", stage, hex(sip.unwrapinstance(manager)), tasks,
              file=sys.stderr, flush=True)

    def quitting():
        trace_tasks("aboutToQuit")
        with (evidence / "desktop.txt").open("a", encoding="utf-8") as stream:
            print("QGIS_ABOUT_TO_QUIT", file=stream)
    QgsApplication.instance().aboutToQuit.connect(quitting)
    with (evidence / "desktop.txt").open("x", encoding="utf-8") as log:
        try:
            if not __debug__:
                raise RuntimeError("Desktop assertions disabled")
            print(Qgis.QGIS_VERSION, sys.version, os.getpid(), file=log, flush=True)
            utils.updateAvailablePlugins()
            assert utils.loadPlugin("survey_tools") and utils.startPlugin("survey_tools")
            registry = QgsApplication.processingRegistry()
            algorithm_id = "surveytools:neighborhood_services"
            assert registry.algorithmById(algorithm_id)
            assert registry.algorithmById("surveytools:workflow")
            assert registry.algorithmById("surveytools:geo_boundary")
            for action in ("match","combine","hierarchy","places","local_osm"):
                assert registry.algorithmById("surveytools:geo_"+action)
            plugin = utils.plugins["survey_tools"]
            plugin.globe_action.trigger()
            assert plugin.studio.isVisible() and plugin.studio.offline.isChecked()
            assert plugin.studio.grab().save(str(evidence / "global-atlas.png"))
            plugin.studio.close()
            assert Path(sys.modules["survey_tools"].__file__).resolve().parent == Path(os.environ["QA_PLUGIN"]).resolve()
            print("Loaded package from", sys.modules["survey_tools"].__file__, file=log)
            def close_dialog():
                dialog = QApplication.activeModalWidget()
                if isinstance(dialog, QDialog):
                    dialog.grab().save(str(evidence / "survey-dialog.png"))
                    dialog.accept()
            QTimer.singleShot(300, close_dialog)
            plugin.action.trigger()
            assert (evidence / "survey-dialog.png").is_file(), "Missing plugin dialog capture"
            print("Plugin menu action opened modal dialog", file=log)
            assert registry.algorithmById("surveytools:atlas")
            plugin.navigator.trigger()
            plugin.automation.trigger()
            plugin.editor.builder.template(4)
            from survey_tools.wizard import ProjectWizard
            wizard=ProjectWizard(plugin.editor)
            wizard.show()
            QApplication.processEvents()
            assert wizard.grab().save(str(evidence / "wizard.png"))
            wizard.close()
            for n,lang in enumerate(("en","ar")):
                plugin.hub.lang.setCurrentIndex(1-n)
                plugin.editor.language.setCurrentIndex(n)
                QApplication.processEvents()
                plugin.editor.builder.fit()
                QApplication.processEvents()
                assert plugin.hub.grab().save(str(evidence / f"home-{lang}.png"))
                assert plugin.editor.grab().save(str(evidence / f"builder-{lang}.png"))
            if "Night Mapping" in QgsApplication.uiThemes():
                QgsApplication.setUITheme("Night Mapping")
                print("Applied Night Mapping", file=log)
                for widget, name, size in ((plugin.hub, "home", (735, 490)),
                                            (plugin.editor, "builder", (860, 580))):
                    widget.resize(*size)
                    QApplication.processEvents()
                    plugin.editor.builder.fit()
                    image = widget.grab()
                    print(name, widget.size(), "device ratio", image.devicePixelRatio(), file=log)
                    assert image.save(str(evidence / f"{name}-dark-ar.png"))
                assert plugin.editor.height() <= 580
                QgsApplication.setUITheme("default")
            else:
                print("Night Mapping unavailable", file=log)
            plugin.hub.hide()
            plugin.editor.hide()
            project = QgsProject.instance()
            load = runpy.run_path(str(root / "qgis/import_survey_points.py"))["load_survey_points"]
            layer = load(root / "examples/survey_points.csv", 32635)
            geometry = next(layer.getFeatures()).geometry()
            point = geometry.constGet()
            assert layer.featureCount() == 3 and (point.x(), point.y(), point.z()) == (777000.125, 3456000.5, 12.75)
            for crs in (4326, 2263):
                try:
                    load(root / "examples/survey_points.csv", crs)
                except ValueError:
                    continue
                raise AssertionError(crs)
            print("Imported 3 PointZ features; rejected geographic and foot-based CRS", file=log)
            polygons = QgsVectorLayer("Polygon?crs=EPSG:32635", "boundary", "memory")
            f = QgsFeature()
            f.setGeometry(QgsGeometry.fromWkt("POLYGON((777000 3456000,777001 3456000,777001 3456001,777000 3456001,777000 3456000))"))
            assert polygons.dataProvider().addFeatures([f])[0]
            count = runpy.run_path(str(root / "qgis/count_points.py"))["count_points"]
            assert next(count(polygons, layer).getFeatures())["point_count"] == 1
            print("Native countpointsinpolygon: 1 of 3 inside", file=log)
            from qgis.core import QgsCoordinateReferenceSystem
            for crs in (QgsCoordinateReferenceSystem("EPSG:3857"), QgsCoordinateReferenceSystem()):
                polygons.setCrs(crs)
                if not crs.isValid():
                    layer.setCrs(crs)
                try:
                    count(polygons, layer)
                except ValueError:
                    continue
                raise AssertionError("Count accepted mismatched or undefined CRS")
            print("Rejected mismatched CRS and two undefined CRS", file=log)
            layout = QgsPrintLayout(project)
            layout.initializeDefaults()
            layout.setName("Survey sheet")
            project.layoutManager().addLayout(layout)
            with TemporaryDirectory() as tmp:
                export = runpy.run_path(str(root / "qgis/export_layouts.py"))["export_layouts"]
                pdf, = export(tmp).glob("*.pdf")
                assert pdf.read_bytes().startswith(b"%PDF")
                print("Exported layout", pdf.name, pdf.stat().st_size, "bytes", file=log)
            project.removeAllMapLayers()
            suite_class = runpy.run_path(str(root / "tests/qgis_workflows.py"))["DialogTests"]
            suite = unittest.defaultTestLoader.loadTestsFromTestCase(suite_class)
            required = suite.countTestCases()
            result = unittest.TextTestRunner(stream=log, verbosity=2).run(suite)
            assert required > 0 and result.testsRun == required
            assert result.wasSuccessful() and not result.skipped
            if os.environ.get("QA_EXTRACTION"):
                runpy.run_path(str(root / "tests/desktop_extraction.py"))["exercise"](root, registry, log)
            runpy.run_path(str(root / "tests/qgis_kit.py"))["verify"](root, log)
            runpy.run_path(str(root / "tests/qgis_kit.py"))["verify_3d"](root,log)
            runpy.run_path(str(root / "tests/qgis_kit.py"))["verify_181"](root,log)
            if os.environ.get("QA_SHARED_CONTROL"):
                runpy.run_path(str(root / "tests/desktop_control.py"), run_name="shared_workload")["exercise"](log)
            assert utils.unloadPlugin("survey_tools")
            assert not registry.algorithmById(algorithm_id)
            assert not registry.algorithmById("surveytools:workflow")
            assert not registry.algorithmById("surveytools:geo_boundary")
            assert not registry.algorithmById("surveytools:atlas")
            assert utils.loadPlugin("survey_tools") and utils.startPlugin("survey_tools")
            assert registry.algorithmById("surveytools:atlas")
            assert utils.unloadPlugin("survey_tools")
            assert registry.providerById("surveytools") is None
            print("Reloaded package and removed provider", file=log, flush=True)
            project.clear()
            project.setDirty(False)
            assert not project.mapLayers()
            print("Global active tasks", QgsApplication.taskManager().countActiveTasks(),
                  [(type(t).__name__, t.description(), int(t.status())) for t in QgsApplication.taskManager().activeTasks()],
                  "pool", QThreadPool.globalInstance().activeThreadCount(),
                  "Python threads", [t.name for t in threading.enumerate()], file=log)
            trace_tasks("cleared")
            print("DESKTOP_ASSERTIONS_DONE", file=log, flush=True)
        except BaseException:
            traceback.print_exc(file=log)
            log.flush()
            project.clear()
            project.setDirty(False)
    QTimer.singleShot(0, utils.iface.mainWindow().close)

QTimer.singleShot(300, probe)
