"""Integration tests for the plugin dialog and native QGIS processing provider."""
import os
import csv
import json
import subprocess
import struct
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from qgis.core import (
    QgsApplication, QgsCoordinateReferenceSystem, QgsFeature, QgsGeometry,
    QgsProject, QgsRectangle, QgsVectorLayer,
)
from osgeo import gdal, osr
from qgis.core import QgsRasterLayer, QgsPointXY
from qgis.PyQt.QtCore import QTimer, Qt
from qgis.PyQt.QtTest import QTest
from qgis.PyQt.QtWidgets import QApplication, QCheckBox, QPushButton, QDialogButtonBox
from qgis.gui import QgsMapCanvas, QgsMapLayerComboBox, QgsFileWidget
from qgis.PyQt.QtWidgets import QMainWindow, QLineEdit, QPlainTextEdit, QTableWidget

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tests"), str(ROOT), "/usr/share/qgis/python/plugins"]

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


def pdf_program(name):
    folder = os.environ.get("QA_POPPLER_BIN")
    return str(Path(folder) / (name + ".exe")) if folder else name


class DialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if QgsApplication.instance() is not None:
            return
        import atexit
        QApplication.setAttribute(Qt.AA_ShareOpenGLContexts, True)
        QgsApplication.setPrefixPath("/usr", True)
        cls.app = QgsApplication([b"survey-tools-tests"], True)
        atexit.register(cls.app.exitQgis)
        cls.app.initQgis()
        Processing.initialize()

    @classmethod
    def tearDownClass(cls):
        from qgis.PyQt.QtCore import QEvent
        import gc
        # Destroy test canvases and Python reference cycles before the registry.
        if hasattr(cls, "app"):
            gc.collect()
            QApplication.sendPostedEvents(None, QEvent.DeferredDelete)

    def setUp(self):
        self.project = QgsProject.instance()
        self.crs = QgsCoordinateReferenceSystem("EPSG:4326")
        self.project.setCrs(self.crs)
        self.iface = Interface()
        self.dialog = SurveyDialog(self.iface)
        self.dialog.language.setCurrentIndex(1)
        from desktop_workspace import desktop_directory
        from contextlib import ExitStack
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.directory = Path(stack.enter_context(desktop_directory()))
        with patch("survey_tools.plugin.QFileDialog.getOpenFileName",
                   return_value=(str(ROOT / "examples/plugin_points.csv"), "")), \
             patch.object(self.dialog, "choose_crs", return_value=self.crs):
            self.assertIn("3", self.dialog.execute()[0])
        self.layer = next(iter(self.project.mapLayers().values()))
        self.dialog.layer.setLayer(self.layer)

    def tearDown(self):
        self.iface.canvas.stopRendering()
        self.iface.canvas.setLayers([])
        self.project.removeAllMapLayers()
        self.dialog.deleteLater()
        self.iface.canvas.deleteLater()
        self.iface.window.deleteLater()

    def test_clean_policy(self):
        from survey_tools.quality import review
        from survey_tools.automation import Host
        from qgis.core import QgsProcessingContext, QgsProcessingFeedback
        layer=QgsVectorLayer("PointZ?crs=EPSG:32635&field=id:string&field=value:string","qa","memory")
        for x,k,v in [(0,"001","  Cairo "), (0,"001",""),(.123,"002","123.00")]:
            f=QgsFeature(layer.fields())
            f.setAttributes([k,v])
            f.setGeometry(QgsGeometry.fromWkt(f"POINT Z ({x} 0 -2)"))
            layer.dataProvider().addFeature(f)
        host=Host(QgsProcessingContext(),QgsProcessingFeedback())
        for mode in ("preview","safe","advanced"):
            folder=self.directory/mode
            output,c=review(host,layer,folder,dict(mode=mode,maps=True,near=1,vertical="local",vertical_tolerance=0.2,approved=True,precision=1,transform="upper"),lambda:None)
            self.assertEqual(c["input"],3)
            self.assertEqual(c["pages"],3 if mode=="preview" else 4)
            self.assertEqual(c["Error"],2)
            self.assertEqual((folder/"cleaned.gpkg").exists(),mode!="preview")
            items=list(output["layer"].getFeatures())
            self.assertEqual(items[0]["value"],dict(preview="  Cairo ",safe="Cairo",advanced="CAIRO")[mode])
            self.assertEqual(items[2].geometry().constGet().z(),-2)
            self.assertEqual(items[0]["id"],"001")
        self.assertEqual(next(layer.getFeatures())["value"],"  Cairo ")
        with self.assertRaises(ValueError):review(host,layer,folder,dict(mode="advanced"),lambda:None)

    def test_inspection_gate(self):
        from survey_tools.quality import review
        from survey_tools.automation import Host
        from survey_tools.workflow import UnsafeData
        from qgis.core import QgsProcessingContext, QgsProcessingFeedback
        host=Host(QgsProcessingContext(),QgsProcessingFeedback())
        zones=QgsVectorLayer("Polygon?crs=EPSG:4326","zones","memory")
        f=QgsFeature()
        f.setGeometry(QgsGeometry.fromWkt("POLYGON((0 0,0 1,1 1,1 0,0 0))"))
        zones.dataProvider().addFeature(f)
        with self.assertRaises(UnsafeData):
            review(host,self.layer,self.directory/"gate",dict(stop="errors",units="m",geometry="point",bounds=[0,0,1,1],vertical="local"),lambda:None,areas=zones,gate=True)
        report=json.loads((self.directory/"gate/report.json").read_text())
        self.assertTrue({"unassigned","crs","missing_z"}<={r["category"] for r in report["rows"]})
        self.assertTrue((self.directory/"gate/issues.gpkg").exists())

    def test_free_graph(self):
        from survey_tools.workflow_dialog import WorkflowDialog
        from survey_tools.workflow import save_workflow,load_workflow
        d=WorkflowDialog(self.iface.window)
        b=d.builder
        b.template(1)
        steps=b.read()["steps"]
        b.arrange("manual")
        b.arrange("snap")
        b.redraw()
        item=next(n for n in b.canvas.scene().items() if n.data(0)==0 and not n.data(1))
        item.setSelected(True)
        item.setPos(-119,83)
        b.arrange("move")
        doc=b.read()
        self.assertEqual(doc["visual"]["nodes"]["read"]["x"],-120)
        save_workflow(doc,self.directory/"view.json",**d.options)
        self.assertEqual(load_workflow(self.directory/"view.json",**d.options),doc)
        b.arrange("manual")
        self.assertEqual(b.read()["steps"],steps)
        d.editor.undo()
        self.assertEqual(b.read(),doc)
        d.editor.redo()
        self.assertFalse(b.read()["visual"]["manual"])
        d.deleteLater()

    def test_full_projects(self):
        from survey_tools.presets import preset
        import processing,shutil
        self.automation_provider()
        for name in ("survey_points.csv","revisit_points.csv","neighborhood_services.gpkg","qgis_field_practice.gpkg"):
            shutil.copy(ROOT/"examples"/name,self.directory)
        for kind in "ABCD":
            path=self.directory/(kind+".json")
            path.write_text(json.dumps(preset(kind)))
            output=self.directory/kind
            output.mkdir()
            try:processing.run("surveytools:workflow",dict(WORKFLOW=str(path),OUTPUT=str(output)))
            except Exception:
                if (output/"workflow-report.json").exists():print((output/"workflow-report.json").read_text()[-1600:])
                raise
            self.assertEqual(json.loads((output/"10_summary.json").read_text())["status"],"success")
            self.assertTrue((output/"10_summary.xlsx").exists())

    def test_project_wizard(self):
        from survey_tools.workflow_dialog import WorkflowDialog,TaskFeedback
        from survey_tools.wizard import ProjectWizard
        d=WorkflowDialog(self.iface.window)
        d.language.setCurrentIndex(1)
        w=ProjectWizard(d)
        w.source.setText(str(ROOT/"examples/survey_points.csv"))
        w.output.setText(str(self.directory))
        w.fields["datum"].setText("Lab")
        self.assertEqual(w.prepare()[0]["steps"][0]["id"],"full_A")
        w.kind.setCurrentIndex(3)
        with self.assertRaises(ValueError):w.prepare()
        w.second.setText(str(ROOT/"examples/revisit_points.csv"))
        w.fields["horizontal"].setText("0.03")
        w.fields["vertical"].setText("0.02")
        self.assertEqual(w.prepare()[0]["steps"][0]["id"],"full_D")
        d.path="test.json"
        d.feedback=TaskFeedback(False)
        d.task=True
        d.monitor.start(d.feedback)
        d.monitor.toggle()
        self.assertTrue(d.feedback.pause.is_set())
        d.monitor.toggle()
        d.monitor.tick()
        d.monitor.finish("Cancelled",None)
        d.task=None
        d.monitor.retry()
        self.assertIn("اختر",d.monitor.info.toPlainText())
        d.task=None
        d.deleteLater()

    def test_project_resume_and_monitor(self):
        import shutil
        from qgis.core import QgsProcessingContext,QgsProcessingFeedback
        from survey_tools.automation import Host,crs_check
        from survey_tools.batch import run_batch
        from survey_tools.workflow_dialog import WorkflowDialog
        from survey_tools.wizard import ProjectWizard
        from qgis.PyQt.QtWidgets import QMessageBox
        from survey_tools.home import KEY
        from qgis.PyQt.QtCore import QSettings
        source=Path(shutil.copy(ROOT/"examples/survey_points.csv",self.directory))
        output=self.directory/"out"
        output.mkdir()
        d=WorkflowDialog(self.iface.window)
        wizard=ProjectWizard(d)
        wizard.source.setText(str(source))
        wizard.output.setText(str(output))
        wizard.fields["datum"].setText("Lab")
        wizard.grid.setChecked(True)
        with patch.object(d,"start") as start:
            wizard.accept()
            start.assert_called_once()
        opts=dict(registry=Host(QgsProcessingContext(),QgsProcessingFeedback()).registry(),crs_check=crs_check)
        def interrupt(i,*args):
            if i==5:raise KeyboardInterrupt()
        with self.assertRaises(KeyboardInterrupt):run_batch(d.path,output,progress=interrupt,recovery="new",**opts)
        original=(output/"02_clean/cleaned.gpkg").read_bytes()
        report=run_batch(d.path,output,recovery="resume",**opts)
        self.assertEqual(report["summary"]["success"],1)
        self.assertEqual((output/"02_clean/cleaned.gpkg").read_bytes(),original)
        with patch("survey_tools.workflow_dialog.QMessageBox.question",return_value=QMessageBox.Yes):
            d.checkpoint()
        self.assertFalse((output/"survey-checkpoint.json").exists())
        d.checkpoint()
        with patch("survey_tools.monitor.QFileDialog.getSaveFileName",return_value=(str(self.directory/"events.json"),"")):
            d.monitor.trim(4,[dict(state="Completed")])
            d.monitor.export()
            d.monitor.clear()
            d.monitor.export()
            self.assertEqual(d.monitor.saved(),[])
        QSettings().remove(KEY+"limit")
        d.deleteLater()

    def test_field_rules(self):
        from survey_tools.automation import Host
        from survey_tools.quality import review
        from qgis.core import QgsProcessingContext,QgsProcessingFeedback
        host=Host(QgsProcessingContext(),QgsProcessingFeedback())
        layer=QgsVectorLayer("Point?crs=EPSG:4326&field=id:string&field=n:string","qa","memory")
        for i,v in enumerate(["-1","NaN","broken","22.0","003"]):
            f=QgsFeature(layer.fields())
            f.setAttributes([str(i),v])
            f.setGeometry(QgsGeometry.fromWkt("POINT(32 10)" if i else "POINT(200 0)"))
            layer.dataProvider().addFeature(f)
        f=QgsFeature(layer.fields())
        layer.dataProvider().addFeature(f)
        review(host,layer,self.directory/"numbers",dict(formats={"n":"digits"},ranges={"n":[-1,20]},population="n",bounds=[5,25,20,40],z_range=[1,2]),lambda:None)
        categories={r["category"] for r in json.loads((self.directory/"numbers/report.json").read_text())["rows"]}
        self.assertTrue({"range","nonfinite","invalid_count","format","possible_axis_swap","type","empty_geometry","coordinate_bounds"}<=categories)
        zone=QgsVectorLayer("Polygon?crs=EPSG:4326","qa","memory")
        parcels=QgsVectorLayer("Polygon?crs=EPSG:4326","qa","memory")
        for data,ring in [(zone,"0 0,0 4,4 4,4 0,0 0"),(parcels,"0 0,0 2,2 2,2 0,0 0"),(parcels,"1 1,1 3,3 3,3 1,1 1"),(parcels,"0 0,2 2,2 0,0 2,0 0")]:
            f=QgsFeature()
            f.setGeometry(QgsGeometry.fromWkt("POLYGON(("+ring+"))"))
            data.dataProvider().addFeature(f)
        review(host,parcels,self.directory/"overlay",dict(overlaps=True,repair=True),lambda:None,areas=zone)
        findings={r["category"] for r in json.loads((self.directory/"overlay/report.json").read_text())["rows"]}
        self.assertTrue({"overlap","gap","invalid_geometry"}<=findings)

    def test_graph_groups(self):
        from survey_tools.workflow_dialog import WorkflowDialog
        d=WorkflowDialog(self.iface.window)
        b=d.builder
        b.template(1)
        def select(*ids):
            b.redraw()
            for n in b.canvas.scene().items():
                if n.data(0) in ids and not n.data(1):n.setSelected(True)
        with patch("qgis.PyQt.QtWidgets.QInputDialog.getText",return_value=("lab",True)):
            for action in ("group","note","align","copy"):
                select(0,1)
                b.arrange(action)
        b.arrange("paste")
        steps=b.read()["steps"]
        self.assertEqual(steps[-1]["params"]["layer"]["step"],steps[-2]["id"])
        select(3,4)
        b.arrange("delete")
        self.assertEqual(len(b.read()["steps"]),3)
        select(0)
        b.arrange("delete")
        self.assertEqual(len(b.read()["steps"]),3)
        d.deleteLater()

    def test_empty_and_repaired(self):
        from survey_tools.automation import Host, excel_table
        from survey_tools.quality import review
        from qgis.core import QgsProcessingContext,QgsProcessingFeedback
        from survey_tools.workflow import UnsafeData
        host=Host(QgsProcessingContext(),QgsProcessingFeedback())
        data=QgsVectorLayer("Polygon?crs=EPSG:32635","grid","memory")
        with self.assertRaises(UnsafeData):review(host,data,self.directory/"empty",{},lambda:None,gate=True)
        with self.assertRaises(ValueError):review(host,data,self.directory/"missing",dict(required=["bad"]),lambda:None)
        with self.assertRaises(ValueError):review(host,data,self.directory/"wrong",dict(mode="safe"),lambda:None,gate=True)
        with self.assertRaises(UnsafeData):review(host,self.layer,self.directory/"wrongcrs",{},lambda:None,areas=data,gate=True)
        f=QgsFeature()
        f.setGeometry(QgsGeometry.fromWkt("POLYGON ((0 0,10 0,10 10,0 10,0 0),(20 20,21 20,21 21,20 20))"))
        data.dataProvider().addFeature(f)
        with self.assertRaises(UnsafeData):review(host,data,self.directory/"invalid",dict(mode="advanced",approved=True,repair=True),lambda:None)
        self.assertFalse((self.directory/"invalid/cleaned.gpkg").exists())
        out=self.directory/"table"
        _,counts=excel_table(self.layer,out,{},lambda:None)
        from survey_tools.reports import spatial
        line=QgsVectorLayer("LineString?crs=EPSG:32635","trace","memory")
        seg=QgsFeature()
        seg.setGeometry(QgsGeometry.fromWkt("LINESTRING(0 0,3 4)"))
        line.dataProvider().addFeature(seg)
        line.updateExtents()
        spatial(line,self.directory/"line",dict(type="distance",maps=True,overview=True),lambda:None)
        self.assertEqual(json.loads((self.directory/"line/report.json").read_text())["rows"][0]["length_m"],5)
        self.assertEqual(counts["written"],3)
        self.assertTrue((out/"results.xlsx").is_file())

    def test_project_identifiers(self):
        from survey_tools.automation import project_xyz,project_compare
        one=self.directory/"a.csv"
        two=self.directory/"b.csv"
        data="point_number,easting,northing,elevation,description\n0001,10,11,0,  Control  \n"
        one.write_text(data)
        two.write_text(data)
        layer=project_xyz(one,32635,lambda:None)[0]["layer"]
        point=next(layer.getFeatures())
        self.assertEqual(point["point_number"],"0001")
        self.assertEqual(point["description"],"  Control  ")
        args=dict(reference=one,observed=two,horizontal_m=.03,vertical_m=.02,vertical_datum="test",epsg=32635,check=lambda:None)
        values,_=project_compare(**args)
        self.assertEqual(len(values["rows"]),1)
        self.assertEqual(next(iter(values["rows"]))[0].number,"0001")
        for other in ["1","001"]:
            two.write_text(data.replace("0001",other))
            with self.assertRaises(ValueError):project_compare(**args)

    def test_decisions_and_diagnostics(self):
        from survey_tools.workflow_dialog import WorkflowDialog
        from survey_tools.review_table import Decisions
        from survey_tools.quality import review
        from survey_tools.automation import Host
        from survey_tools.diagnostic import diagnose
        from qgis.core import QgsProcessingContext,QgsProcessingFeedback
        host=Host(QgsProcessingContext(),QgsProcessingFeedback())
        check=lambda:None
        src=self.directory/"فحص.csv"
        src.write_text("point_number,easting,northing,elevation\n001,1,2,0\n002,3,4,NaN\n001,4,5,6\n")
        for mode in ("preview","quarantine"):
            folder=self.directory/mode
            self.assertEqual(diagnose(src,folder,mode,check)[1],dict(valid=1,rejected=2))
            self.assertEqual(json.loads((folder/"diagnostics.jsonl").read_text().splitlines()[0])["line"],3)
            self.assertEqual((folder/"valid.csv").exists(),mode=="quarantine")
        self.assertIn("001,1,2,0",(folder/"valid.csv").read_text())
        layer=QgsVectorLayer("Point?crs=EPSG:32635&field=town:string","qa","memory")
        for i in range(2):
            f=QgsFeature(layer.fields())
            f.setGeometry(QgsGeometry.fromWkt(f"POINT ({i} 0)"))
            f.setAttributes([" Cairo "])
            layer.dataProvider().addFeature(f)
        review(host,layer,self.directory/"show",{},check)
        d=WorkflowDialog(self.iface.window)
        view=Decisions(d,self.directory/"show/report.json")
        view.zoom(0)
        from survey_tools.presets import preset
        from survey_tools.review_table import open_review
        d.builder.commit(preset("A"))
        with patch("qgis.PyQt.QtWidgets.QInputDialog.getItem",return_value=("clean",True)),patch("qgis.PyQt.QtWidgets.QFileDialog.getOpenFileName",return_value=(str(self.directory/"show/report.json"),"")),patch.object(Decisions,"exec_",lambda dialog: (dialog.select_safe() or 1)):
            open_review(d)
        self.assertEqual(len(next(s["params"]["options"]["accepted"] for s in d.builder.read()["steps"] if s["id"]=="clean")),2)
        view.filters["severity"].setCurrentIndex(1)
        view.select_safe()
        self.assertEqual(len(view.tokens()),2)
        view.table.item(1,0).setCheckState(Qt.Unchecked)
        opts=dict(accepted=view.tokens(),mode="advanced",approved=True)
        output,c=review(host,layer,self.directory/"yes",opts,check)
        self.assertEqual([f[0] for f in output["layer"].getFeatures()],["Cairo"," Cairo "])
        self.assertEqual(c["applied"],1)
        layer.dataProvider().changeAttributeValues({1:{0:" new "}})
        with self.assertRaises(ValueError):review(host,layer,self.directory/"stale",opts,check)
        # Stop asynchronous preview reads before the temporary GeoPackage goes away.
        for preview in d.findChildren(QgsMapCanvas):
            preview.stopRendering()
            preview.setLayers([])
        d.deleteLater()

    def test_metric_and_topology(self):
        from survey_tools.quality import review
        from survey_tools.automation import Host
        from qgis.core import QgsProcessingContext,QgsProcessingFeedback
        host=Host(QgsProcessingContext(),QgsProcessingFeedback())
        for i,(kind,a,b,options,category) in enumerate([
            ("Point","(179.99999 0)","(-179.99999 0)",dict(near_m=3),"near"),
            ("Point","(179.99999 0)","(-179.99999 0)",dict(near_m=2),"checked"),
            ("LineString","(0 0,1 1)","(1 1,0 0)",{},"duplicate_geometry"),
            ("Polygon","((0 0,0 1,1 1,0 0))","((1 1,0 1,0 0,1 1))",dict(overlaps=True,sliver_area=0.51),"duplicate_geometry"),
        ]):
            layer=QgsVectorLayer(kind+"?crs=EPSG:4326","test","memory")
            for wkt in (a,b):
                f=QgsFeature()
                f.setGeometry(QgsGeometry.fromWkt(kind+a if wkt==a else kind+b))
                layer.dataProvider().addFeature(f)
            folder=self.directory/str(i)
            review(host,layer,folder,options,lambda:None)
            self.assertEqual([r["category"] for r in json.loads((folder/"report.json").read_text())["rows"]],[category])

    def test_estimate(self):
        from survey_tools.monitor import estimate
        rows=[dict(status="success",duration_s=2)]*3
        self.assertIn("Estimating",estimate(rows[:2],(2,5,1)))
        self.assertEqual(estimate(rows,(3,5,1)),"≈ 4 s")
        rows[2]=dict(status="success",duration_s=10)
        self.assertIn("Unavailable",estimate(rows,(3,5,1)))

    def test_selected_maps(self):
        from survey_tools.reports import document
        fid=next(self.layer.getFeatures()).id()
        for layout in ("table","statistics"):
            dest=self.directory/layout
            _,counts=document("issues",[(1,"Warning","near","x","0","1","review","review","",1)],dest,dict(language="ar",maps=True,layout=layout,selected=[fid],overview=True,label="id"),lambda:None,inserts=[(self.layer,"اختبار",None)])
            self.assertEqual(counts["pages"],3)
        with self.assertRaises(ValueError):
            document("issues",[],self.directory/"invalid",dict(maps=True,selected=[999999]),lambda:None,inserts=[(self.layer,"Map",None)])

    def test_draft_graphs(self):
        from survey_tools.workflow_dialog import WorkflowDialog
        d=WorkflowDialog(self.iface.window)
        b=d.builder
        for n in (10,50,100):
            steps=[dict(id="read",operation="import_xy",params=dict(source="data.csv",epsg=32635))]
            for i in range(1,n):
                steps.append(dict(id=f"s{i}",operation="validate",params=dict(layer=dict(step=steps[-1]["id"],output="layer"))))
            self.assertTrue(b.commit(dict(steps=steps,version=1)))
            b.fit()
            b.disconnect_port(1,"layer")
            with self.assertRaises(ValueError):b.read()
            QTest.keyClick(b.canvas,Qt.Key_Z,Qt.ControlModifier)
            self.assertEqual(b.read()["steps"],steps)
            b.disconnect_port(1,"layer")
            self.assertTrue(b.connect_ports((0,">layer"),(1,"layer")))
            self.assertEqual(b.read()["steps"],steps)
            b.arrange("manual")
            path=self.directory/f"{n}.json"
            with patch("qgis.PyQt.QtWidgets.QFileDialog.getSaveFileName",return_value=(str(path),"")):
                b.legacy()
            self.assertEqual(json.loads(path.read_text()),dict(version=1,steps=steps))
        d.deleteLater()

    def test_organized_projects(self):
        from survey_tools.presets import preset
        import processing,shutil
        self.automation_provider()
        for name in ("survey_points.csv","revisit_points.csv","neighborhood_services.gpkg","qgis_field_practice.gpkg"):
            shutil.copy(ROOT/"examples"/name,self.directory)
        for k in "ABCD":
            source=self.directory/(k+".json")
            source.write_text(json.dumps(preset(k,organized=True,spreadsheet=True,layout="table")))
            out=self.directory/k
            out.mkdir()
            result=processing.run("surveytools:workflow",dict(WORKFLOW=str(source),OUTPUT=str(out)))
            self.assertTrue(Path(result["REPORT"]).is_file())
            stem=out/"10_Final_Summary/10_summary"
            self.assertTrue(stem.with_suffix(".pdf").read_bytes().startswith(b"%PDF"))
            data=json.loads(stem.with_suffix(".json").read_text())
            self.assertEqual(data["status"],"success")
            self.assertEqual(data["unresolved"],int(k=="B"))  # deliberately missing population
            for path in data["files"]:self.assertTrue((out/path).is_file())

    def test_canvas_interaction(self):
        from survey_tools.workflow_dialog import WorkflowDialog
        from survey_tools.builder import MIME
        from qgis.PyQt.QtCore import QMimeData,QPoint
        from unittest.mock import Mock
        d=WorkflowDialog(self.iface.window)
        b=d.builder
        canvas=b.canvas
        d.show()
        QApplication.processEvents()
        b.template(1)
        b.fit()
        QTest.keyClick(canvas,Qt.Key_F)
        def point(i,key):
            item=next(x for x in canvas.scene().items() if x.data(0)==i and x.data(1)==key)
            return canvas.mapFromScene(item.sceneBoundingRect().center())
        pos=point(1,"layer")
        QTest.mouseClick(canvas.viewport(),Qt.RightButton,pos=pos)
        with self.assertRaises(ValueError):b.read()
        QTest.mousePress(canvas.viewport(),Qt.LeftButton,pos=point(0,">layer"))
        QTest.mouseRelease(canvas.viewport(),Qt.LeftButton,pos=point(1,"layer"))
        self.assertEqual(b.read()["steps"][1]["params"]["layer"]["step"],"read")
        b.arrange("manual")
        QTest.mouseClick(canvas.viewport(),Qt.LeftButton,pos=point(0,None))
        QTest.keyClick(canvas,Qt.Key_C,Qt.ControlModifier)
        n=len(b.read()["steps"])
        QTest.keyClick(canvas,Qt.Key_V,Qt.ControlModifier)
        self.assertEqual(len(b.read()["steps"]),n+1)
        QTest.keyClick(canvas,Qt.Key_Z,Qt.ControlModifier)
        QTest.keyClick(canvas,Qt.Key_Z,Qt.ControlModifier|Qt.ShiftModifier)
        event=Mock()
        event.modifiers.return_value=Qt.ControlModifier
        event.angleDelta.return_value=QPoint(0,-120)
        canvas.wheelEvent(event)
        data=QMimeData()
        data.setData(MIME,b"clean")
        event.mimeData.return_value=data
        event.pos.return_value=point(0,None)
        with patch.object(b,"configure") as edit:
            canvas.dragEnterEvent(event)
            canvas.dropEvent(event)
            canvas.mouseDoubleClickEvent(event)
            self.assertEqual(edit.call_count,2)
        with patch("survey_tools.builder.QDrag") as drag:
            b.library.setCurrentRow(0)
            b.library.startDrag(Qt.CopyAction)
            drag.return_value.exec_.assert_called_once()
        d.hide()
        d.deleteLater()

    def test_session_discovery(self):
        from survey_tools.workflow_dialog import WorkflowDialog,TaskFeedback
        from survey_tools.home import KEY
        from qgis.PyQt.QtCore import QSettings
        doc=ROOT/"examples/points.json"
        d=WorkflowDialog(self.iface.window)
        d.path=str(doc)
        d.output=str(self.directory)
        d.feedback=TaskFeedback(False)
        d.feedback.recovery="new"
        d.discovery.setChecked(True)
        d.remember_session()
        (self.directory/"survey-checkpoint.json").write_text("{}")
        try:
            second=WorkflowDialog(self.iface.window)
            self.assertTrue(second.restore.isEnabled())
            second.restore_session()
            self.assertEqual(second.path,d.path)
            self.assertEqual(second.recovery.currentIndex(),2)
            second.remember_session(True)
            self.assertFalse(QSettings().contains(KEY+"unfinished"))
            second.deleteLater()
        finally:
            QSettings().remove(KEY+"unfinished")
            d.deleteLater()

    def test_xy_permutations(self):
        from survey_tools.operations import import_points
        for i,row in enumerate(("2,001,1","2,001","2,001,1,3","NaN,001,1","2,,1")):
            source=self.directory/"نقط.csv"
            source.write_text("y,id,x\n\n"+row+"\n")
            args=(source,QgsCoordinateReferenceSystem("EPSG:4326"),lambda en,ar:en)
            if i:
                with self.assertRaises(ValueError):import_points(*args)
            else:
                f=next(import_points(*args).getFeatures())
                self.assertEqual((f["id"],f.geometry().asPoint()),("001",QgsPointXY(1,2)))

    def test_publication_interrupted(self):
        from survey_tools.pages import collection
        from survey_tools.publication import publish
        for case in ("file.csv","points.gpkg","sheet.xlsx","map.pdf","atlas.pdf"):
            out=self.directory/case
            with self.assertRaises(OSError):
                with patch("survey_tools.pages.publish") as mocked:
                    def interrupted(src,dest,check):
                        if src.name==case:
                            raise OSError(28,"injected")
                        return publish(src,dest,check)
                    mocked.side_effect=interrupted
                    with collection(out,lambda:None) as tmp:
                        (tmp/"000.csv").write_bytes(b"complete")
                        (tmp/case).write_bytes(b"synthetic")
            self.assertFalse(out.exists())

    def test_large_review_selection(self):
        from survey_tools.reports import document
        from zipfile import ZipFile
        dest=self.directory/"large"
        ids=list(range(10000))
        document("issues",[],dest,dict(highlight=ids),lambda:None)
        self.assertEqual(json.loads((dest/"report.json").read_text())["metadata"]["highlight"],ids)
        with ZipFile(dest/"report.xlsx") as z:
            self.assertEqual(z.read("xl/worksheets/sheet3.xml").count(b"<row>"),10001)

    def test_atlas_data_processing(self):
        import processing
        from qgis.core import QgsProcessingException
        from survey_tools.geo_algorithm import TITLES
        self.automation_provider()
        for key in TITLES:
            self.assertTrue(QgsApplication.processingRegistry().algorithmById("surveytools:geo_"+key))
        src=self.directory/"نقط.csv"
        original="x,y,code,name\n29,31,001,مصر\n29,31,001,مصر\n30,31,002,\n"
        src.write_text(original,encoding="utf8")
        def execute(key,dest,options,**extra):
            return processing.run("surveytools:geo_"+key,dict(OPTIONS=json.dumps(options),OUTPUT=str(self.directory/dest),**extra))
        opts=dict(source_epsg=4326,required=["name"],target_epsg=3857)
        output=execute("import","geo",opts,SOURCE=str(src),TARGET="EPSG:3857")
        info=json.loads(Path(output["METADATA"]).read_bytes())
        self.assertEqual(info["quality"]["duplicates"],1)
        self.assertEqual(info["quality"]["missing"],{"name":1})
        layer=QgsVectorLayer(output["DATA"],"point","ogr")
        f=next(layer.getFeatures())
        self.assertEqual(f["code"],"001")
        self.assertAlmostEqual(f.geometry().asPoint().x(),3228265.233,places=2)
        del layer
        q=execute("quality","q",{},SOURCE=output["DATA"])
        self.assertEqual(json.loads(Path(q["METADATA"]).read_bytes())["quality"]["valid"],3)
        self.assertEqual(src.read_text(encoding="utf8"),original)
        with self.assertRaises(QgsProcessingException):execute("import","geo",opts,SOURCE=str(src))
        with self.assertRaises(QgsProcessingException):execute("import","bad",{},SOURCE=str(src))
        self.assertFalse((self.directory/"bad").exists())
        d=execute("discover","catalog",dict(registry_only=True))
        self.assertIn("gb",json.loads(Path(d["METADATA"]).read_bytes())["providers"])
        path=self.directory/"data.json"
        path.write_text(json.dumps(dict(version=1,steps=[dict(id="read",operation="geo_import",params=dict(source="$input",options=opts,destination="converted"))])))
        target=self.directory/"batch"
        target.mkdir()
        result=processing.run("surveytools:workflow",dict(WORKFLOW=str(path),OUTPUT=str(target),FILES=[str(src)]))
        self.assertEqual(json.loads(Path(result["REPORT"]).read_bytes())["summary"]["success"],1)
        self.assertTrue((target/"نقط_converted/data.gpkg").exists())

    def test_atlas_spatial(self):
        from qgis.core import QgsProcessingContext,QgsProcessingFeedback
        from survey_tools.automation import Host
        from survey_tools.geo_spatial import spatial,wrapped,boxes
        host=Host(QgsProcessingContext(),QgsProcessingFeedback())
        def layer(kind,geoms):
            result=QgsVectorLayer(kind+"?crs=EPSG:4326","test","memory")
            for wkt in geoms:
                f=QgsFeature()
                f.setGeometry(QgsGeometry.fromWkt(wkt))
                self.assertTrue(result.dataProvider().addFeature(f))
            result.updateExtents()
            return result
        areas=layer("Polygon",["POLYGON((0 0,1 0,1 1,0 1,0 0))","POLYGON((1 0,2 0,2 1,1 1,1 0))"])
        points=layer("Point",["POINT(0.5 0.5)","POINT(1 0.5)","POINT(3 3)"])
        def op(mode,source=points):
            return spatial(host,source,areas,dict(operation=mode),lambda:None)
        counts,stats=op("count")
        self.assertEqual([stats[k] for k in ("assigned","ambiguous","outside")],[1,1,1])
        self.assertEqual(sum(f["service_count"] for f in counts.getFeatures()),1)
        for key,n in [("join",3),("clip",2),("intersection",3),("extract",2)]:
            self.assertEqual(op(key)[0].featureCount(),n)
        self.assertEqual(op("bbox",areas)[0].featureCount(),2)
        self.assertAlmostEqual(next(op("measure",areas)[0].getFeatures())["area_m2"]/1e9,12.3088,places=3)
        with self.assertRaises(ValueError):op("clip",layer("Polygon",["POLYGON((0 0,1 1,0 1,1 0,0 0))"]))
        fiji=wrapped(QgsGeometry.fromWkt("POLYGON((179 -18,-179 -18,-179 -17,179 -17,179 -18))"))
        self.assertEqual(len(fiji.asGeometryCollection()),2)
        self.assertAlmostEqual(fiji.area(),2)
        self.assertEqual(len(boxes([179,-18,-179,-17])),2)

    def test_atlas_osm(self):
        from survey_tools.geo_osm import collect
        from survey_tools.geo_store import GeoError
        from osgeo import gdal
        src=self.directory/"example.osm"
        src.write_text('<osm version="0.6" generator="test"><node id="1" lat="31" lon="29"><tag k="amenity" v="school"/><tag k="name" v="'+'س'*310+'"/></node></osm>',encoding="utf8")
        opts=dict(categories=["schools"])
        if int(gdal.VersionInfo())<3070000:
            with self.assertRaises(GeoError):collect([src],opts,lambda:None)
            return
        layers,dup=collect([src,src],opts,lambda:None)
        self.assertEqual(dup,1)
        item=next(layers["Point"].getFeatures())
        self.assertEqual(item["osm_ref"],"node/1")
        self.assertEqual(item["name"],"س"*310)

    def test_atlas_formats(self):
        from osgeo import gdal,osr
        from qgis.core import QgsProcessingContext,QgsProcessingFeedback
        from survey_tools.automation import Host
        from survey_tools.geo_engine import run
        from survey_tools.geo_store import GeoError
        from zipfile import ZipFile
        def check():pass
        host=Host(QgsProcessingContext(),QgsProcessingFeedback())
        src=self.directory/"region.geojson"
        polygon=dict(type="Polygon",coordinates=[[[0,0],[1,0],[1,1],[0,0]]])
        src.write_text(json.dumps(dict(type="FeatureCollection",features=[dict(type="Feature",properties={"name":"Example"},geometry=polygon)])))
        for ext,driver in (("shp","ESRI Shapefile"),("fgb","FlatGeobuf"),("kml","KML")):
            path=self.directory/("data."+ext)
            self.assertTrue(gdal.VectorTranslate(str(path),str(src),format=driver))
            self.assertEqual(run(host,"import",self.directory/ext,{},check,source=path)[1]["features"],1)
        with ZipFile(self.directory/"data.zip","w") as z:z.write(src,"folder/region.geojson")
        out=self.directory/"out"
        run(host,"import",out,dict(member="folder/region.geojson"),check,source=self.directory/"data.zip")
        with self.assertRaises(GeoError):
            run(host,"import",self.directory/"invalid",dict(target_epsg=999999),check,source=src)
        with self.assertRaises(InterruptedError):
            run(host,"import",self.directory/"stopped",{},lambda:(_ for _ in ()).throw(InterruptedError()),source=src)
        self.assertFalse((self.directory/"stopped").exists())
        path=self.directory/"tile.tif"
        ds=gdal.GetDriverByName("GTiff").Create(str(path),2,3,1)
        srs=osr.SpatialReference()
        srs.ImportFromEPSG(4326)
        ds.SetSpatialRef(srs)
        ds.SetGeoTransform((28,.1,0,31,0,-.1))
        ds=None
        run(host,"raster",self.directory/"raster",{},check,source=path)
        self.assertEqual(path.read_bytes(),(self.directory/"raster/data.tif").read_bytes())

    def test_atlas_catalog(self):
        from survey_tools.geo_engine import run,Cache
        from survey_tools.geo_store import GeoError
        from survey_tools.geo_catalog import GB
        from survey_tools.automation import Host
        from qgis.core import QgsProcessingContext,QgsProcessingFeedback
        host=Host(QgsProcessingContext(),QgsProcessingFeedback())
        cache=Cache(self.directory/"cache")
        def fixture(url,path,*args,**kwargs):
            catalog=[dict(boundaryType="ADM1",boundaryISO="EGY",boundaryID="version1",gjDownloadURL=GB+"fixture",boundaryName="Egypt",boundaryLicense="test",boundarySource="fixture")]
            features=[dict(type="Feature",properties=dict(shapeName="الإسكندرية",shapeID=str(i)),geometry=dict(type="Polygon",coordinates=[[[i,0],[i+1,0],[i+1,1],[i,0]]])) for i in (1,2)]
            path.write_text(json.dumps(catalog if url==GB else dict(type="FeatureCollection",features=features)))
            return dict(bytes=path.stat().st_size)
        def get(name,**options):
            return run(host,"boundary",self.directory/name,dict(iso="EGY",**options),lambda:None,store=cache)[1]["features"]
        with patch("survey_tools.geo_store.transfer",fixture):
            self.assertEqual(get("first",level=1,query="الاسكندرية"),2)
        cache.offline=True
        self.assertEqual(get("second",level=1,id="2"),1)
        with self.assertRaises(GeoError):get("wrong",level=2)
        with self.assertRaises(GeoError):get("unknown",level=1,id="3")

    def test_atlas_osm_workflow(self):
        import processing
        from osgeo import gdal
        from survey_tools.geo_engine import Cache,run
        from survey_tools.automation import Host
        from qgis.core import QgsProcessingContext,QgsProcessingFeedback
        from survey_tools.geo_store import GeoError
        self.automation_provider()
        def check():pass
        host=Host(QgsProcessingContext(),QgsProcessingFeedback())
        cache=Cache(self.directory/"cache")
        def fixture(url,path,*args,**kwargs):
            path.write_bytes(b'<osm version="0.6" generator="test"><node id="1" lat="31" lon="29"><tag k="amenity" v="school"/></node><node id="2" lat="32" lon="29"><tag k="amenity" v="school"/></node></osm>')
            return dict(bytes=path.stat().st_size)
        o=dict(provider="overpass",categories=["schools"],bbox=[28.99,30.99,29.01,31.01],sites=True)
        path=self.directory/"education"
        with patch("survey_tools.geo_store.transfer",fixture):
            if int(gdal.VersionInfo())<3070000:
                with self.assertRaises(GeoError):run(host,"osm",path,o,check,store=cache)
                return
            data=run(host,"osm",path,o,check,store=cache)
        self.assertEqual(data[1]["features"],1)
        self.assertTrue((path/"Point.gpkg").exists())
        source=self.directory/"local.osm"
        fixture("",source)
        local=run(host,"local_osm",self.directory/"offline-sites",dict(categories=["schools"],sites=True,bbox=o["bbox"]),check,source=source)
        self.assertEqual(local[1]["features"],1)
        with patch("survey_tools.geo_store.transfer",fixture),patch("survey_tools.geo_store.wait"):
            split=self.directory/"split"
            repeated=run(host,"osm",split,dict(o,max_span=.015),check,store=Cache(self.directory/"split-cache"))
            self.assertEqual(repeated[1]["features"],1)
            self.assertEqual(len(json.loads((split/"metadata.json").read_bytes())["receipts"]),4)
        out = self.directory / "selection"
        processing.run(
            "surveytools:geo_spatial",
            dict(
                SOURCE=str(path / "data.gpkg"),
                OPTIONS=json.dumps(dict(operation="extent", bbox=o["bbox"])),
                OUTPUT=str(out),
            ),
        )
        info = json.loads((out / "metadata.json").read_bytes())
        self.assertEqual(info["quality"]["total"], 1)
        self.assertEqual(info["inputs"][0]["license"], "ODbL 1.0")
        self.assertTrue(info["inputs"][0]["metadata_sha256"])
        from survey_tools.geo_store import NetworkError

        cache.refresh = True
        with (
            patch(
                "survey_tools.geo_store.transfer",
                side_effect=NetworkError("Provider HTTP 502"),
            ),
            patch("survey_tools.geo_store.wait"),
        ):
            fallback = self.directory / "cached"
            recovered = run(
                host, "osm", fallback, dict(o, fallback="cache"), check, store=cache
            )
            self.assertEqual(recovered[1]["features"], 1)
            self.assertEqual(
                json.loads((fallback / "metadata.json").read_bytes())["fallback"][
                    "error"
                ]["http"],
                502,
            )
        run(
            host,
            "cache",
            self.directory / "delete",
            dict(clear=cache.keys()[0]),
            check,
            store=cache,
        )
        self.assertFalse(cache.keys())

    def test_global_grid(self):
        import numpy as np
        from osgeo import gdal, osr
        from survey_tools.geo_grid import grid
        from survey_tools.geo_store import GeoError
        from survey_tools.geo_import import distance, crs
        from qgis.core import QgsCoordinateTransformContext, QgsPointXY, QgsGeometry

        measure = distance(crs(4326), QgsCoordinateTransformContext())
        self.assertAlmostEqual(
            measure.measureLine(QgsPointXY(0, 0), QgsPointXY(1, 0)),
            111319.490793,
            places=3,
        )
        square = QgsGeometry.fromWkt("POLYGON((0 0,1 0,1 1,0 1,0 0))")
        self.assertAlmostEqual(measure.measureArea(square), 12308778361, delta=1)
        paths = []
        for i in (0, 2):
            p = self.directory / f"{i}.tif"
            ds = gdal.GetDriverByName("GTiff").Create(str(p), 2, 2, 1, gdal.GDT_Float32)
            ds.SetGeoTransform((i, 1, 0, 2, 0, -1))
            ref = osr.SpatialReference()
            ref.ImportFromEPSG(4326)
            ds.SetProjection(ref.ExportToWkt())
            ds.GetRasterBand(1).SetNoDataValue(-9999)
            ds.GetRasterBand(1).WriteArray(
                np.array([[1, 2], [-9999, 4]], dtype="float32")
            )
            ds = None
            paths.append(p)

        def read(kind, n=1, mask=None, **opts):
            folder = self.directory / str(len(list(self.directory.iterdir())))
            folder.mkdir()
            return grid(
                paths[:n], folder, dict(opts, product=kind), lambda: None, mask
            )["bands"][0]

        self.assertEqual(read("count")["population"], 7)
        self.assertEqual(read("count", bbox=[1, 0, 2, 2])["population"], 6)
        self.assertNotIn("population", read("count", validation="sample"))
        self.assertEqual(read("category", 2)["classes"], [1, 2, 4])
        self.assertEqual(
            read("climate", units="mm", variable="rain", period="2020")["missing"], 1
        )
        self.assertGreater(read("elevation", target_epsg=3857)["valid"], 0)
        for kind, params in [
            ("count", dict(resolution=2)),
            ("count", dict(target_epsg=3857)),
            ("category", dict(resampling="bilinear")),
            ("climate", {}),
        ]:
            with self.assertRaises(GeoError):
                read(kind, **params)
        mask = self.directory / "zone.geojson"
        mask.write_text(
            '{"type":"Feature","properties":{},"geometry":{"type":"Polygon","coordinates":[[[1,0],[2,0],[2,2],[1,2],[1,0]]]}}'
        )
        self.assertEqual(read("count", mask=mask)["population"], 6)

    def test_global_inputs(self):
        import processing
        from survey_tools.excel import workbook
        from osgeo import gdal
        from qgis.core import QgsVectorLayer

        self.automation_provider()

        def execute(action, name, source, options, **extra):
            params = dict(
                SOURCE=str(source),
                OUTPUT=str(self.directory / name),
                OPTIONS=json.dumps(options),
                **extra,
            )
            result = processing.run("surveytools:geo_" + action, params)
            return json.loads(Path(result["METADATA"]).read_bytes())

        files = []
        for i in range(2):
            src = self.directory / f"{i}.csv"
            src.write_text(f"x,y,id,name\n30,31,001,مدرسة{i}\n", encoding="utf8")
            execute("import", str(i), src, dict(source_epsg=4326))
            files.append(self.directory / str(i) / "data.gpkg")
        opts = dict(
            mapping=[dict(id="id", name="name")] * 2,
            namespaces=["station"] * 2,
            policy="prefer_left",
        )
        result = execute("combine", "both", files[0], opts, AREAS=str(files[1]))
        self.assertEqual(result["conflicts"], 1)
        combined = QgsVectorLayer(str(self.directory / "both/data.gpkg"), "both", "ogr")
        self.assertEqual(
            [(f["id"], f["name"]) for f in combined.getFeatures()],
            [("001", "مدرسة0")] * 2,
        )
        del combined
        review = execute("match", "match", files[0], opts, AREAS=str(files[1]))
        self.assertEqual(sum(review["review"].values()), 1)
        if gdal.GetDriverByName("XLSX"):
            path = self.directory / "عينة.xlsx"
            with workbook(path, ["x", "y", "id"]) as write:
                write([31, 30, "001"])
            report = execute(
                "import", "sheet", path, dict(source_epsg=4326, layer="Results")
            )
            self.assertEqual(report["quality"]["valid"], 1)

    def test_global_cache(self):
        from survey_tools.geo_budget import snapshot
        from survey_tools.geo_store import Cache, filehash
        from survey_tools.geo_resume import proxy_handlers

        proxy_handlers("naturalearth.s3.amazonaws.com")
        cache = Cache(self.directory / "derivatives")
        receipt = dict(key="1" * 64, sha256="a" * 64)
        builds = []

        def access(n, tag="schools"):
            folder = self.directory / str(n)
            folder.mkdir()

            def build():
                (folder / "data.gpkg").write_bytes(b"synthetic")
                builds.append(n)
                return dict(
                    outputs={}, sha256=filehash(folder / "data.gpkg", lambda: None)
                )

            return snapshot(
                cache, receipt, dict(categories=[tag]), folder, lambda: None, build
            )["processed_cache"]

        self.assertEqual(access(0), "built")
        self.assertEqual(access(1), "hit")
        next(cache.root.glob("derived-*/data.gpkg")).write_bytes(b"corrupt")
        self.assertEqual(access(2), "built")
        self.assertEqual(access(3, "parks"), "built")
        receipt.update(sha256="b" * 64)
        self.assertEqual(access(4), "built")
        self.assertEqual(builds, [0, 2, 3, 4])

    def test_global_hierarchy(self):
        from survey_tools.geo_engine import run
        from survey_tools.geo_store import GeoError
        from survey_tools.geo_credits import credits
        from survey_tools.automation import Host
        from qgis.core import QgsProcessingContext, QgsProcessingFeedback

        host = Host(QgsProcessingContext(), QgsProcessingFeedback())
        check = lambda: None

        def layer(name, polygons):
            path = self.directory / (name + ".geojson")
            features = [
                dict(
                    type="Feature",
                    properties=dict(code=str(i), parent="0"),
                    geometry=dict(
                        type="Polygon",
                        coordinates=[[[w, w], [w, e], [e, e], [e, w], [w, w]]],
                    ),
                )
                for i, (w, e) in enumerate(polygons)
            ]
            path.write_text(
                json.dumps(dict(type="FeatureCollection", features=features))
            )
            return run(host, "import", self.directory / name, {}, check, source=path)[
                0
            ]["layer"]

        children = layer("children", [(1, 2), (3, 6), (9, 10)])
        parents = layer("parents", [(0, 5), (0.5, 4)])
        options = dict(mapping=[dict(id="code", parent="parent"), dict(id="code")])
        dest = self.directory / "comparison"
        run(host, "hierarchy", dest, options, check, layer=children, areas=parents)
        data = json.loads((dest / "metadata.json").read_bytes())
        self.assertEqual(
            data["review"],
            {
                "validated": 1,
                "candidate": 1,
                "ambiguous": 1,
                "code conflict": 2,
                "border": 1,
            },
        )
        reviews = [
            json.loads(line)
            for line in (dest / "review.jsonl").read_text().splitlines()
        ]
        self.assertGreater(max(r.get("intersection_m2", 0) for r in reviews), 0)
        credits(dest, [children, parents], check)
        self.assertTrue((dest / "credits.pdf").read_bytes().startswith(b"%PDF"))
        self.assertTrue(json.loads((dest / "credits.json").read_bytes())["warnings"])
        for ix, bad in enumerate(
            (dict(radius_m=0), dict(mapping=[dict(id="wrong")] * 2))
        ):
            output = self.directory / f"failure{ix}"
            with self.assertRaises(GeoError):
                run(host, "match", output, bad, check, layer=children, areas=parents)
            self.assertFalse(output.exists())
        del children, parents

    def test_global_tile_provider(self):
        from survey_tools.geo_grid import tiles
        from survey_tools.geo_store import Cache, GeoError
        from survey_tools.geo_engine import run
        from survey_tools.automation import Host
        from qgis.core import QgsProcessingContext, QgsProcessingFeedback
        import numpy as np

        host = Host(QgsProcessingContext(), QgsProcessingFeedback())
        cache = Cache(self.directory / "tiles")

        def fixture(url, path, *args, **kw):
            ds = gdal.GetDriverByName("GTiff").Create(
                str(path), 2, 2, 1, gdal.GDT_Float32
            )
            ds.SetGeoTransform((1 if "E001" in url else 0, 0.5, 0, 1, 0, -0.5))
            ref = osr.SpatialReference()
            ref.ImportFromEPSG(4326)
            ds.SetProjection(ref.ExportToWkt())
            band = ds.GetRasterBand(1)
            band.SetNoDataValue(-9999)
            band.WriteArray(np.array([[1, 2], [3, 4]], dtype="float32"))
            band = ds = None
            return dict(bytes=path.stat().st_size)

        for box in ([179, 1, -179, 2], [0, 0, 20, 10]):
            with self.assertRaises(GeoError):
                tiles("dem", dict(bbox=box))

        def request(name, options):
            target = self.directory / name
            run(host, "raster", target, options, lambda: None, store=cache)
            return json.loads((target / "metadata.json").read_bytes())

        opts = dict(provider="dem", bbox=[0, 0, 2, 1])
        with (
            patch("survey_tools.geo_store.transfer", fixture),
            patch("survey_tools.geo_store.wait"),
        ):
            result = request("region", opts)
            self.assertEqual(len(result["tiles"]), 2)
            self.assertEqual(result["quality"]["bands"][0]["valid"], 8)
            people = request(
                "population", dict(provider="worldpop", year=2015, iso="FJI")
            )
            self.assertEqual(people["units"], "people/cell")
            self.assertEqual(people["quality"]["bands"][0]["population"], 10)
        cache.offline = True
        self.assertEqual(
            request("offline", opts)["quality"]["bands"], result["quality"]["bands"]
        )
        with self.assertRaises(GeoError):
            request("miss", dict(provider="worldpop", year=2018, iso="FJI"))

    def test_thematic_style(self):
        import runpy
        self.automation_provider()
        from qgis.core import QgsApplication
        self.assertIsNotNone(QgsApplication.processingRegistry().algorithmById("surveytools:thematic_style"))
        runpy.run_path(str(ROOT / "qa/phase4c2/checks.py"))["verify"](self.directory)

    def test_thematic_plan(self):
        import runpy
        self.automation_provider()
        from qgis.core import QgsApplication
        self.assertIsNotNone(QgsApplication.processingRegistry().algorithmById("surveytools:thematic_plan"))
        runpy.run_path(str(ROOT / "qa/phase4c1/verify.py"))["verify"](self.directory)

    def test_f1_profile_links(self):
        import runpy
        runpy.run_path(str(ROOT / "qa/phase4f1/verify.py"))["verify"](self.directory)

    def test_e6_session_recovery(self):
        import runpy
        runpy.run_path(str(ROOT / "qa/phase4e6/verify.py"))["verify"](self.directory)

    def test_e5_height_cache_union(self):
        import runpy
        runpy.run_path(str(ROOT / "qa/phase4e5/verify.py"))["verify"](self.directory)

    def test_e4_sources(self):
        import runpy
        runpy.run_path(str(ROOT / "qa/phase4e4/verify.py"))["verify"](self.directory)

    def test_e3_canvas(self):
        import runpy
        runpy.run_path(str(ROOT / "qa/phase4e3/verify.py"))["verify"](self.directory)

    def test_wrapped_preview(self):
        from survey_tools.globe_window import Dialog
        from survey_tools.globe_data import record
        from qgis.PyQt.QtCore import Qt,QPoint
        from qgis.PyQt.QtTest import QTest
        d=Dialog(None,False,self.directory)
        self.addCleanup(d.close)
        d.show()
        row=record(QgsGeometry.fromWkt("MULTIPOLYGON(((179 0,179 1,180 1,180 0,179 0)),((-180 0,-180 1,-179 1,-179 0,-180 0)))"),"local","custom",1,"a","1","seam")
        d.set_entries([row])
        d.map.fit()
        canvas=d.map.canvas
        self.assertEqual(canvas.mapSettings().destinationCrs().authid(),"EPSG:3832")
        self.assertLess(canvas.extent().width(),3000000)
        d.map.mode.setCurrentIndex(3)
        view=canvas.viewport()
        for p in [QPoint(40,40),QPoint(60,60)]:
            QTest.mouseClick(view,Qt.LeftButton,pos=p)
        self.assertEqual(len(d.map.capture.path),2)
        QTest.keyClick(canvas,Qt.Key_Backspace)
        self.assertEqual(len(d.map.capture.path),1)
        QTest.keyClick(canvas,Qt.Key_Escape)
        self.assertFalse(d.map.capture.path)
        d.dispose()
        self.assertFalse(canvas.layers())
        self.assertIsNone(canvas.mapTool())
        d.submit("closed",lambda *_:1,lambda _:None)
        self.assertIsNone(d.job)

    def test_country_and_cached_names(self):
        import runpy
        runpy.run_path(str(ROOT / "qa/phase4e2/verify.py"))["verify"](self.directory)

    def test_edition_and_parent_review(self):
        import runpy
        runpy.run_path(str(ROOT / "qa/phase4e1/verify.py"))["verify"](self.directory)

    def test_atlas_stream_and_editions(self):
        from survey_tools.globe_prepare import clip
        from survey_tools.globe_data import record,rows
        from survey_tools.globe_panels import compare
        from qgis.core import QgsCoordinateTransformContext
        layer=QgsVectorLayer("Polygon?crs=EPSG:4326&field=id:string&field=name:string","regions","memory")
        from qgis.core import QgsRectangle
        for i in range(3):
            f=QgsFeature(layer.fields())
            f.setAttributes([str(i),"東京"])
            f.setGeometry(QgsGeometry.fromRect(QgsRectangle(i,0,i+1,1)))
            self.assertTrue(layer.dataProvider().addFeature(f))
        g=QgsGeometry.fromRect(QgsRectangle(0,0,2,1))
        parent=record(g,"local","custom",0,"v","0","parent")
        entries=rows(layer,"local","custom",1,"v","",lambda:None,parent,"id","name")
        self.assertEqual(len(entries),2)
        self.assertTrue(all(r["candidate"] and r["share"]==1 for r in entries))
        self.assertIn("100.0000%",compare(entries,entries,lambda:None))
        stream=clip(layer,g,dict(geometry=0,conditions=["id",">","0"]),QgsCoordinateTransformContext(),lambda:None)
        self.assertEqual([f["id"] for f in stream.getFeatures()],["1"])

    def test_globe_widgets(self):
        from survey_tools.globe_window import Dialog
        from survey_tools.globe_data import record
        from survey_tools.globe_prepare import coverage
        from survey_tools.geo_store import GeoError
        from qgis.PyQt.QtCore import Qt
        from qgis.PyQt.QtTest import QTest
        g=QgsGeometry.fromWkt("POLYGON((0 0,0 1,1 1,1 0,0 0))")
        from survey_tools.globe_data import geom
        circle=QgsGeometry.fromWkt("POINT(0 0)").buffer(1,1024)
        dense=record(circle,"local","custom",1,"1","002","dense")
        self.assertLess(len(geom(dense,preview=True).asWkb()),len(dense["wkb"]))
        self.assertEqual(bytes(circle.asWkb()),bytes(geom(dense).asWkb()))
        r=record(g,"local","custom",1,"1","001","بَيْت")
        d=Dialog(None,True,self.directory)
        self.addCleanup(d.close)
        d.show()
        self.assertEqual(d.layoutDirection(),Qt.RightToLeft)
        self.assertTrue(d.offline.isChecked())
        from survey_tools.globe import SOURCES
        for src in SOURCES:
            d.source.setCurrentIndex(SOURCES.index(src))
            self.assertTrue(d.details.text())
        d.source.setCurrentIndex(SOURCES.index("local_osm"))
        self.assertNotIn("geofabrik",d.details.text().lower())
        self.assertIn("OpenStreetMap",d.details.text())
        self.assertIn("ODbL",d.details.text())
        d.source.setCurrentIndex(SOURCES.index("osm"))
        self.assertIn("geofabrik",d.details.text().lower())
        d.source.setCurrentIndex(0)
        d.set_entries([r])
        d.filter.setText("بيت")
        d.search_all()
        self.assertEqual(d.model.rowCount(),1)
        d.pick(QgsGeometry.fromWkt("POINT(0.2 0.3)"))
        self.assertEqual(d.highlights(),[r])
        QTest.mouseClick(d.add, Qt.LeftButton)
        self.assertEqual(d.rows,[r])
        preset=d.snapshot()
        d.undo(-1)
        self.assertFalse(d.rows)
        d.undo(1)
        d.apply(preset)
        self.assertEqual(d.rows,[r])
        d.custom.setChecked(True)
        d.pick(g)
        self.assertEqual(len(d.rows),2)
        with self.assertRaises(GeoError):coverage(d.rows,False,lambda:None)
        self.assertEqual(coverage(d.rows,True,lambda:None)[0].featureCount(),1)
        d.close()
        d.show()
        self.assertEqual(d.nav.count(),7)

    def test_globe_tasks(self):
        from survey_tools.globe_window import Dialog
        from qgis.PyQt.QtCore import QEventLoop,QTimer
        d=Dialog(None,False,self.directory)
        self.addCleanup(d.close)
        d.show()
        results=[]
        loop=QEventLoop()
        timer=QTimer()
        timer.setSingleShot(True)
        timer.timeout.connect(loop.quit)
        d.settled.connect(lambda ok:loop.quit())
        d.submit("old",lambda check,p:1,results.append)
        d.pause_job()
        self.assertTrue(d.job.hold.is_set())
        d.pause_job()
        d.submit("new",lambda check,p:2,results.append)
        timer.start(15000)
        loop.exec_()
        self.assertEqual(results,[2])
        with patch("survey_tools.geo_store.transfer",side_effect=AssertionError("offline")) as guard:
            d.world.click()
            timer.start(15000)
            loop.exec_()
            guard.assert_not_called()
            self.assertIsNone(d.job)
            self.assertIn("Failed",d.info.text())
        d.custom.setChecked(True)
        d.pick(QgsGeometry.fromWkt("POLYGON((2 2,2 3,3 3,3 2,2 2))"))
        root=self.directory/"حدود"
        d.output.setText(str(root))
        d.start.click()
        self.assertIsNotNone(d.job)
        timer.start(15000)
        loop.exec_()
        self.assertTrue((root/"complete/summary.json").is_file(),d.info.text())
        import processing
        self.automation_provider()
        out=self.directory/"audited"
        out.mkdir()
        report=processing.run("surveytools:workflow",dict(WORKFLOW=str(root/"complete/quality-batch.json"),OUTPUT=str(out),FILES=[str(root/"coverage/data.gpkg")]))
        self.assertEqual(json.loads(Path(report["REPORT"]).read_bytes())["summary"]["success"],1)
        d.start.click()
        self.assertIsNone(d.job)
        d.submit("close",lambda check,p:3,results.append)
        d.close()
        self.assertIsNone(d.job)
        self.assertEqual(results,[2])

    def test_osm_collection_crs(self):
        from survey_tools.geo_osm import _collect
        geom=QgsGeometry.fromWkt("GEOMETRYCOLLECTION (POINT(1 1), LINESTRING(1 1,2 2))")
        with patch("survey_tools.geo_osm.objects",return_value=[("r1",{"amenity":"school"},"test",geom.asWkb())]):
            layers,_=_collect(["probe"],{"categories":["schools"]},lambda:None,{},[],lambda item:False)
        layer=layers["GeometryCollection"]
        self.assertEqual(layer.crs().authid(),"EPSG:4326")
        self.assertEqual(layer.featureCount(),1)
        self.assertFalse(next(layer.getFeatures()).geometry().isEmpty())

    def automation_provider(self):
        from survey_tools.service_workflow import SurveyProvider

        registry = QgsApplication.processingRegistry()
        if not registry.providerById("surveytools"):
            provider = SurveyProvider()
            self.assertTrue(registry.addProvider(provider))
            self.addCleanup(registry.removeProvider, provider)
        return registry.algorithmById("surveytools:workflow")

    def workflow(self, name, **params):
        import processing
        from qgis.core import QgsProcessingException

        self.automation_provider()
        target = self.directory / name
        target.mkdir()
        result = processing.run(
            "surveytools:workflow",
            {
                "WORKFLOW": str(ROOT / "examples" / (name + ".json")),
                "OUTPUT": str(target),
                **params,
            },
        )
        report = json.loads(Path(result["REPORT"]).read_text(encoding="utf8"))
        self.assertEqual(report["summary"]["failed"], 0)
        with self.assertRaises(QgsProcessingException):
            processing.run(
                "surveytools:workflow",
                {
                    "WORKFLOW": str(ROOT / "examples" / (name + ".json")),
                    "OUTPUT": str(target),
                    **params,
                },
            )
        return target, report

    def test_projected_point_report(self):
        import processing
        self.automation_provider()
        target, report = self.workflow("points")
        self.assertEqual(report["summary"]["success"], 1)
        document = json.loads((ROOT / "examples/points.json").read_text())
        document["steps"][-1]["operation"] = "export_csv"
        document["steps"][-1]["params"]["destination"] = "xyz.csv"
        path = self.directory / "xyz.json"
        path.write_text(json.dumps(document))
        source = self.directory / "survey_points.csv"
        source.write_bytes((ROOT / "examples/survey_points.csv").read_bytes())
        processing.run("surveytools:workflow", {"WORKFLOW": str(path), "OUTPUT": str(self.directory)})
        with (self.directory / "xyz.csv").open() as stream:
            row = next(csv.DictReader(stream))
        self.assertEqual(row["point_number"], "101")
        self.assertAlmostEqual(float(row["x"]), 29.907222957, places=7)
        self.assertAlmostEqual(float(row["y"]), 31.205325519, places=7)
        self.assertEqual(float(row["z"]), 12.75)

    def test_builder_templates(self):
        import processing
        import shutil
        from survey_tools.workflow_dialog import WorkflowDialog
        from survey_tools.templates import TEMPLATES
        self.automation_provider()
        dialog = WorkflowDialog(None)
        self.addCleanup(dialog.deleteLater)
        for fixture in ("survey_points.csv","revisit_points.csv","neighborhood_services.gpkg","qgis_field_practice.gpkg"):
            shutil.copy(ROOT / "examples" / fixture, self.directory)
        b = dialog.builder
        for i, template in enumerate(TEMPLATES,1):
            b.template(i)
            path = self.directory / f"test{i}.json"
            with patch("survey_tools.workflow_dialog.QFileDialog.getSaveFileName", return_value=(str(path),"")):
                dialog.save()
            self.assertEqual(json.loads(path.read_text(encoding="utf8")),template)
            output=self.directory/str(i)
            output.mkdir()
            result=processing.run("surveytools:workflow",dict(WORKFLOW=str(path),OUTPUT=str(output)))
            self.assertEqual(json.loads(Path(result["REPORT"]).read_text())["summary"]["success"],1)
        self.assertFalse(b.connect_ports((1,">layer"),(1,"layer")))
        self.assertFalse(b.connect_ports((4,">layer"),(1,"layer")))
        self.assertTrue(b.connect_ports((0,">layer"),(4,"layer")))
        dialog.editor.undo()
        self.assertEqual(b.read(),TEMPLATES[-1])
        dialog.editor.redo()
        self.assertNotEqual(b.read(),TEMPLATES[-1])
        with patch("survey_tools.workflow_dialog.QMessageBox.question",return_value=0):
            b.reset()
        self.assertTrue(b.read()["steps"])
        b.filter("measure")
        b.zoom(1.2)
        b.fit()

    def test_repeat_menu_unload_after_deferred_delete(self):
        from unittest.mock import Mock
        from qgis.PyQt.QtCore import QEvent
        from survey_tools.plugin import SurveyTools
        plugin = SurveyTools(self.iface)
        plugin.initProcessing = Mock()
        self.iface.addPluginToMenu = Mock()
        self.iface.removePluginMenu = Mock()
        plugin.initGui()
        actions = [plugin.action, plugin.navigator, plugin.automation, plugin.globe_action]
        plugin.unload()
        for action in actions:
            QApplication.sendPostedEvents(action, QEvent.DeferredDelete)
        plugin.unload()
        self.assertEqual(self.iface.removePluginMenu.call_count, 4)
        plugin.initGui()
        plugin.initGui()
        self.assertEqual(self.iface.addPluginToMenu.call_count, 8)
        plugin.unload()

    def test_overlapping_provider_releases(self):
        from unittest.mock import Mock
        from survey_tools.plugin import SurveyTools
        # Private registry so a failing test cannot remove Desktop's provider.
        with patch("survey_tools.plugin.QgsApplication") as app:
            reg = app.processingRegistry.return_value
            reg.providerById.return_value = None
            first, second = SurveyTools(self.iface), SurveyTools(self.iface)
            first.initProcessing()
            reg.providerById.return_value = first.provider
            a = first._provider_release()
            second.initProcessing()
            b = second._provider_release()
            a()
            a()
            reg.removeProvider.assert_not_called()
            b()
            b()
            reg.removeProvider.assert_called_once_with(reg.providerById.return_value)
            reg.reset_mock()
            reg.providerById.return_value = Mock(retiring=False)
            with self.assertRaises(RuntimeError):
                first.initProcessing()
            reg.addProvider.assert_not_called()
            reg.providerById.return_value = None
            reg.addProvider.return_value = False
            with self.assertRaises(RuntimeError):
                first.initProcessing()
            first.unload()
            reg.removeProvider.assert_not_called()

    def test_menu_lifecycle(self):
        from survey_tools import classFactory
        from unittest.mock import Mock
        self.iface.addPluginToMenu=Mock()
        self.iface.removePluginMenu=Mock()
        plugin=classFactory(self.iface)
        registry=QgsApplication.processingRegistry()
        existing=registry.providerById("surveytools")
        if existing:
            # The packaged Desktop run already owns the live provider.
            plugin.initProcessing=lambda:None
        plugin.initGui()
        self.assertEqual(self.iface.addPluginToMenu.call_count,4)
        plugin.navigator.trigger()
        plugin.automation.trigger()
        self.assertTrue(plugin.hub.isVisible())
        self.assertTrue(plugin.editor.isVisible())
        with patch("survey_tools.plugin.SurveyDialog.exec_",return_value=0):
            plugin.action.trigger()
        plugin.unload()
        self.assertEqual(self.iface.removePluginMenu.call_count,4)
        self.assertEqual(bool(registry.providerById("surveytools")),bool(existing))

    def test_active_editor_unload(self):
        from unittest.mock import Mock
        from survey_tools.plugin import SurveyTools
        from qgis.PyQt.QtCore import QEventLoop
        from qgis.PyQt import sip
        self.iface.addPluginToMenu = Mock()
        self.iface.removePluginMenu = Mock()
        plugin = SurveyTools(self.iface)
        registry = QgsApplication.processingRegistry()
        if registry.providerById("surveytools"):
            plugin.initProcessing = lambda: None
        plugin.initGui()
        plugin.open_workflow()
        editor = plugin.editor
        path = ROOT / "examples/batch_xy.json"
        editor.path = str(path)
        editor.editor.setPlainText(path.read_text())
        source = self.directory / "stop.csv"
        source.write_text("id,x,y\n" + "a,1,2\n" * 50000)
        editor.files = [str(source)]
        editor.output = str(self.directory)
        loop = QEventLoop()
        editor.destroyed.connect(loop.quit)
        editor.start()
        timer = QTimer()
        timer.timeout.connect(loop.quit)
        timer.start(15000)
        plugin.unload()
        # A synchronous cancellation can queue deleteLater at the outer
        # event-loop level. Flush that request before entering a nested loop.
        from qgis.PyQt.QtCore import QEvent
        QApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        if not sip.isdeleted(editor):
            loop.exec_()
        timer.stop()
        self.assertTrue(sip.isdeleted(editor))
        self.assertFalse((self.directory / "stop_checked.csv").exists())

    def test_disposed_runner_without_execution(self):
        from survey_tools.workflow_dialog import WorkflowDialog, TaskFeedback
        from qgis.PyQt import sip
        from qgis.PyQt.QtCore import QObject
        editor = WorkflowDialog(None)
        self.addCleanup(editor.deleteLater)
        editor.feedback = TaskFeedback(False)
        editor.feedback.cancel()
        editor.settings.setEnabled(False)
        editor.task = editor._runner = QObject()
        editor.runner_disposed()
        self.assertIsNotNone(editor.task)
        sip.delete(editor.task)
        editor.runner_disposed()
        self.assertIsNone(editor.task)
        self.assertIsNone(editor.feedback)
        self.assertTrue(editor.settings.isEnabled())
        self.assertIn("Cancelled", editor.status.text())

    def test_preflight_clears_previous_success(self):
        from survey_tools.workflow_dialog import WorkflowDialog
        dialog = WorkflowDialog(None)
        self.addCleanup(dialog.deleteLater)
        dialog.bar.setValue(100)
        dialog.builder.states["read"] = "success"
        dialog.start()
        self.assertEqual(dialog.bar.value(), 0)
        self.assertFalse(dialog.builder.states)
        self.assertNotIn("workflow-report.json", dialog.status.text())

    def test_document_recovery(self):
        from survey_tools.pages import collection
        from survey_tools.reports import spatial,safe_cell
        from survey_tools.atlas import extent_for
        from survey_tools.publication import publish
        self.assertEqual(safe_cell(" =SUM(A1)"),"' =SUM(A1)")
        extent=QgsRectangle(0,0,1000,1000)
        with self.assertRaises(ValueError):
            extent_for(extent,10,100)
        self.assertAlmostEqual(extent_for(extent,10,10000).width(),1800)
        target=self.directory/"نتائج"
        def interrupted(source,path,check):
            if path.name=="b":
                raise PermissionError()
            publish(source,path,check)
        with patch("survey_tools.pages.publish",interrupted), self.assertRaises(PermissionError):
            with collection(target,lambda:None) as folder:
                for name in ("a","b"):
                    (folder/name).write_text("test")
        self.assertFalse(target.exists())
        with self.assertRaises(ValueError):
            spatial(self.layer,target,dict(type="distance"),lambda:None)
        with self.assertRaises(ValueError):
            spatial(self.layer,target,dict(type="coordinates",logo=target),lambda:None)
        self.assertFalse(target.exists())
        logo=Path(sys.modules["survey_tools"].__file__).parent/"icon.png"
        spatial(self.layer,target,dict(type="coordinates",logo=logo),lambda:None)
        self.assertTrue((target/"report.pdf").exists())

    def test_keyboard_accessibility(self):
        from survey_tools.workflow_dialog import WorkflowDialog
        from survey_tools.home import Home
        from survey_tools.plugin import SurveyTools
        hub = Home(SurveyTools(self.iface))
        editor = WorkflowDialog(None)
        for window in (hub, editor):
            self.addCleanup(window.deleteLater)
        hub.show()
        hub.activateWindow()
        QApplication.processEvents()
        hub.nav.setFocus()
        QTest.keyClick(hub.nav, Qt.Key_F, Qt.ControlModifier)
        self.assertTrue(hub.query.hasFocus())
        QTest.keyClicks(hub.query, "CSV")
        self.assertEqual(hub.list.count(), 2)
        QTest.keyClick(hub.query, Qt.Key_Tab)
        self.assertTrue(hub.list.hasFocus())
        editor.show()
        editor.activateWindow()
        QApplication.processEvents()
        for n, direction in enumerate([Qt.LeftToRight, Qt.RightToLeft]):
            hub.lang.setCurrentIndex(1 - n)
            editor.language.setCurrentIndex(n)
            self.assertEqual(editor.layoutDirection(), direction)
            self.assertEqual(hub.layoutDirection(), direction)
            builder = editor.builder
            for widget in (hub.lang, hub.nav, hub.list, editor.bar, builder.canvas,
                           builder.library, builder.search, editor.editor):
                self.assertTrue(widget.accessibleName())
            for button, label, _ in builder.controls:
                if label in ("↑", "↓", "−", "+"):
                    self.assertTrue(button.accessibleName())
            builder.library.setFocus()
            builder.library.setCurrentRow(0)
            with patch.object(builder, "configure") as edit:
                QTest.keyClick(builder.library, Qt.Key_Return)
                edit.assert_called_once()
        hub.hide()
        editor.hide()

    def test_home(self):
        from survey_tools.home import KEY,Home,load,remember
        from survey_tools.plugin import SurveyTools
        from qgis.PyQt.QtCore import QSettings
        settings=QSettings()
        old={k:settings.value(k) for k in settings.allKeys() if k.startswith(KEY)}
        def restore():
            settings.remove(KEY.rstrip("/"))
            for k,v in old.items():settings.setValue(k,v)
        self.addCleanup(restore)
        settings.remove(KEY.rstrip("/"))
        plugin=SurveyTools(self.iface)
        hub=Home(plugin)
        self.addCleanup(hub.deleteLater)
        self.assertEqual(hub.list.count(),23)
        hub.lang.setCurrentIndex(0)
        self.assertEqual(hub.layoutDirection(),Qt.RightToLeft)
        hub.query.setText("CSV")
        self.assertEqual(hub.list.count(),2)
        hub.toggle()
        hub.nav.setCurrentRow(6)
        self.assertEqual(hub.list.count(),1)
        hub.toggle()
        self.assertFalse(load("stars"))
        hub.query.clear()
        remember(5,"success")
        self.assertFalse(load("history"))
        hub.nav.setCurrentRow(9)
        hub.opt.setChecked(True)
        remember(2,"success")
        hub.nav.setCurrentRow(8)
        self.assertEqual(hub.index(),2)
        with patch.object(hub.tools,"exec_") as launch:
            hub.launch()
            launch.assert_called_once()
        hub.erase()
        self.assertFalse(load("recent"))
        hub.nav.setCurrentRow(10)
        self.assertIn("USAGE",hub.detail.text())
        hub.nav.setCurrentRow(5)
        hub.list.setCurrentRow(3)
        hub.launch()
        self.addCleanup(plugin.editor.deleteLater)
        self.assertEqual(plugin.editor.builder.search.text(),"report")

    def test_large_point_loader(self):
        from survey_tools.point_import import survey_layer
        source=self.directory/"نقاط.csv"
        source.write_text("point_number,easting,northing,elevation\n"+"".join(f"{i},1,2,0\n" for i in range(1,2050)))
        with self.assertRaises(ValueError):
            survey_layer(source,4326)
        layer=survey_layer(source,32635)
        self.assertEqual(layer.featureCount(),2049)
        from survey_tools.automation import validate
        self.assertEqual(validate(layer,lambda:None)[1]["issues"],2048)

    def test_builder_edit(self):
        from survey_tools.workflow_dialog import WorkflowDialog
        from survey_tools.templates import TEMPLATES
        from qgis.PyQt.QtWidgets import QDialog
        self.automation_provider()
        d=WorkflowDialog(None)
        self.addCleanup(d.deleteLater)
        b=d.builder
        d.start()
        with patch("survey_tools.workflow_dialog.QFileDialog") as files:
            files.getExistingDirectory.return_value=str(self.directory)
            files.getOpenFileNames.return_value=(["test.csv"],"")
            d.choose_files()
            self.assertTrue(d.files)
            d.choose_folder()
            d.choose_output()
            d.clear()
            self.assertFalse(d.folder)
            files.getOpenFileName.return_value=(str(ROOT/"examples/reports.json"),"")
            d.open_file()
            doc=b.read()
            with patch.object(QDialog,"exec_",return_value=1):
                for i in range(len(doc["steps"])):
                    b.configure(index=i)
                    self.assertEqual(b.read(),doc)
                b.configure(name="validate")
                self.assertEqual(len(b.read()["steps"]),len(doc["steps"])+1)
            self.assertIsNone(b.selected())
            b.edit()
            b.library.setCurrentRow(0)
            with patch.object(b,"configure") as configure:
                b.add()
                configure.assert_called_once()
                with patch.object(b,"selected",return_value=0):
                    b.edit()
                    self.assertEqual(configure.call_count,2)
            with patch("survey_tools.builder.QMessageBox.information") as preview:
                b.preview()
                preview.assert_called_once()
            with patch.object(b,"selected",return_value=0):
                b.change("up")
                b.change("down")
                b.change("copy")
                b.change("remove")
            self.assertFalse(b.commit(dict(version=1,steps=[])))
            with patch.object(d,"may_replace",return_value=True):
                b.reset()
                self.assertFalse(b.read()["steps"])
                b.template(3)
                self.assertEqual(b.read(),TEMPLATES[2])
            files.getSaveFileName.return_value=(str(self.directory/"saved.json"),"")
            d.save()
            d.save()
            self.assertTrue(d.status.text())
            d.editor.setPlainText("{")
            b.configure(name="validate")
            b.preview()

    def test_reports(self):
        from survey_tools.reports import spatial,external
        root,_ = self.workflow("reports")
        def read(kind):
            folder = root/kind
            self.assertIn(b"%%EOF",(folder/"report.pdf").read_bytes()[-50:])
            result = json.loads((folder/"report.json").read_text(encoding="utf8"))
            with (folder/"report.csv").open(encoding="utf-8-sig") as stream:
                self.assertEqual(len(list(csv.DictReader(stream))),len(result["rows"]))
            return result
        self.assertEqual(read("comparison")["summary"]["counts"]["review"],1)
        self.assertEqual(read("quality")["rows"],[])
        self.assertEqual(read("coordinates")["summary"]["records"],3)
        self.assertEqual(read("traverse")["metadata"]["perimeter_m"],400)
        self.assertAlmostEqual(read("area")["rows"][0]["area_m2"],1000000,places=1)
        self.assertIsNone(read("population")["rows"][2]["population"])
        for kind in ("batch","workflow"):
            external(root/"workflow-report.json",root/kind,dict(type=kind),lambda:None)
            self.assertEqual(read(kind)["rows"][0]["status"],"success")
        lines=self.sample_layer("LineString",["LINESTRING(0 0,3 4)"]*51)
        _,counts=spatial(lines,root/"distance",dict(type="distance"),lambda:None)
        self.assertEqual(counts["pages"],4)
        row=read("distance")["rows"][0]
        self.assertEqual(row["length_m"],5)
        self.assertAlmostEqual(row["azimuth_deg"],36.86989765)
        spatial(lines,root/"short",dict(type="distance",summary=True),lambda:None)
        self.assertFalse(read("short")["rows"])

    def test_independent_grid_and_z(self):
        from survey_tools.automation import Host
        from qgis.core import QgsProcessingContext, QgsProcessingFeedback
        # UTM 35N false easting and zero northing are the equator at 27° E.
        layer = QgsVectorLayer("PointZ?crs=EPSG:32635", "origin", "memory")
        point = QgsFeature()
        point.setGeometry(QgsGeometry.fromWkt("POINT Z(500000 0 -4.125)"))
        self.assertTrue(layer.dataProvider().addFeature(point))
        host = Host(QgsProcessingContext(), QgsProcessingFeedback())
        output, _ = host.transform(layer, 4326, lambda: None)
        geom = next(output["layer"].getFeatures()).geometry()
        pt = geom.constGet()
        self.assertAlmostEqual(pt.x(), 27, places=9)
        self.assertAlmostEqual(pt.y(), 0, places=9)
        self.assertEqual(pt.z(), -4.125)

    def test_atlas_against_independent_rectangles(self):
        root, _ = self.workflow("atlas")
        with (root/"schools/pages.csv").open(encoding="utf-8-sig") as stream:
            rows = {r["name"]: r for r in csv.DictReader(stream)}
        self.assertEqual(set(rows), set("ABCD"))
        for i, pop in enumerate((10000, 5000, None, 0)):
            r = rows["ABCD"[i]]
            # The fixture is four adjacent 1 km squares on an equal-area grid.
            count = sum(i*1000 < x < (i+1)*1000 for x in (200,600,2200,3200))
            self.assertEqual(int(r["services"]), count)
            self.assertAlmostEqual(float(r["area_km2"]), 1, places=6)
            if pop is not None:
                self.assertAlmostEqual(float(r["pop_km2"]), pop, delta=0.01)
            else:
                self.assertEqual(r["pop_km2"], "")
            if pop:
                self.assertAlmostEqual(float(r["svc_10k"]), count * 10000 / pop)
            else:
                self.assertEqual(r["svc_10k"], "")
            self.assertAlmostEqual((float(r["xmin"])+float(r["xmax"]))/2, 2880500+i*1000)

    def test_atlas(self):
        import processing
        from qgis.core import QgsPrintLayout, QgsLayoutItemMap, QgsLayoutSize
        from survey_tools.atlas import atlas
        from survey_tools.workflow import Cancelled
        target, _ = self.workflow("atlas")
        folder = target / "schools"
        self.assertEqual(len(list(folder.glob("*.pdf"))), 5)
        self.assertEqual(len(list(folder.glob("*.png"))), 4)
        from qgis.PyQt.QtGui import QImage
        # Count red marker interiors on a scanline through each square centre.
        # Exclude the legend, border and overview. Empty district B must be blank.
        for page, expected in enumerate((2, 0, 1, 1), 1):
            image = QImage(str(folder / f"{page:04}.png"))
            self.assertFalse(image.isNull())
            y = round(image.height()*1010/2100)
            runs = 0
            inside = False
            for x in range(round(image.width()*100/2970), round(image.width()*1900/2970)):
                pixel = image.pixelColor(x, y)
                marker = pixel.red() > 160 and pixel.green() < 120 and pixel.blue() < 95
                if marker and not inside:
                    runs += 1
                inside = marker
            self.assertEqual(runs, expected)
        info = subprocess.check_output([pdf_program("pdfinfo"), str(folder/"atlas.pdf")],
                                       env={**os.environ, "LC_ALL":"C"}, text=True)
        self.assertRegex(info, r"(?m)^Pages:\s+4$")
        with (folder/"pages.csv").open(encoding="utf-8-sig") as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual([r["services"] for r in rows], ["2","0","1","1"])
        self.assertAlmostEqual(float(rows[0]["area_km2"]), 1)
        self.assertEqual(rows[3]["svc_10k"], "")
        self.assertEqual(rows[2]["pop_km2"], "")
        self.assertAlmostEqual(float(rows[0]["ymax"])-float(rows[0]["ymin"]),1200)
        source = ROOT / "examples/neighborhood_services.gpkg"
        a,b = [QgsVectorLayer(f"{source}|layername={n}",n,"ogr") for n in ("neighborhoods","schools")]
        self.project.addMapLayers([a,b],False)
        def stop():
            raise Cancelled()
        with self.assertRaises(Cancelled):
            atlas(a,b,"district","population",target/"cancel",{},stop)
        self.assertFalse((target/"cancel").exists())
        layout = QgsPrintLayout(self.project)
        layout.initializeDefaults()
        layout.setName("QA template")
        item = QgsLayoutItemMap(layout)
        item.attemptResize(QgsLayoutSize(150,110))
        layout.addLayoutItem(item)
        manager = self.project.layoutManager()
        self.assertTrue(manager.addLayout(layout))
        self.addCleanup(manager.removeLayout,layout)
        extent = item.extent().toString()
        processing.run("surveytools:atlas",dict(AREAS=a,SERVICES=b,NAME="district",POPULATION="population",
                         OUTPUT=str(target/"native"),LAYOUT=layout.name()))
        self.assertEqual(extent,item.extent().toString())
        self.assertFalse(item.layers())
        self.assertTrue((target/"native/atlas.pdf").read_bytes().startswith(b"%PDF"))

    def test_json_services(self):
        target, report = self.workflow("services")
        layer = QgsVectorLayer(str(target / "districts.gpkg"), "districts", "ogr")
        self.project.addMapLayer(layer)
        self.assertEqual(layer.featureCount(), 4)
        with (target / "districts.csv").open(encoding="utf8") as stream:
            rows = {r["district"]: r for r in csv.DictReader(stream)}
        self.assertEqual(rows["C"]["population"], "")
        self.assertEqual(float(rows["D"]["population"]), 0)
        for feature in layer.getFeatures():
            row = rows[feature["district"]]
            self.assertEqual(float(row["service_count"]), feature["service_count"])
            self.assertAlmostEqual(feature["area_m2"], feature["area_km2"] * 1e6, places=5)
        self.assertNotIn("area_m2", rows["A"])

    def test_json_repeat(self):
        target, report = self.workflow("repeat_survey")
        self.assertEqual(report["files"][0]["steps"][0]["counts"],
                         dict(within=1, review=1, new=1, missing=1))
        with (target / "repeat_report.csv").open() as stream:
            self.assertEqual([r["status"] for r in csv.DictReader(stream)], ["within", "review", "missing", "new"])

    def test_json_batches(self):
        target, report = self.workflow("batch_xy", FOLDER=str(ROOT / "examples/batch"))
        self.assertEqual(report["summary"]["success"], 2)
        self.assertEqual(report["files"][1]["steps"][1]["counts"]["issues"], 1)
        with (target / "غرب_checked.csv").open() as stream:
            self.assertEqual(next(csv.DictReader(stream)), dict(id="01", x="30.1", y="30.1"))
        target, report = self.workflow("batch_lengths", FILES=[str(ROOT / "examples/qgis_field_practice.gpkg")])
        with (target / "qgis_field_practice_lengths.csv").open() as stream:
            self.assertGreater(float(next(csv.DictReader(stream))["length_m"]), 0)

    def test_editor_cancellation(self):
        from survey_tools.workflow_dialog import WorkflowDialog
        from qgis.PyQt.QtCore import QEventLoop
        self.automation_provider()
        dialog = WorkflowDialog(None)
        self.addCleanup(dialog.deleteLater)
        with patch("survey_tools.workflow_dialog.QFileDialog.getOpenFileName",
                   return_value=(str(ROOT / "examples/batch_xy.json"), "")):
            dialog.open_file()
        copy = self.directory / "تجربة.json"
        with patch("survey_tools.workflow_dialog.QFileDialog.getSaveFileName",
                   return_value=(str(copy), "")):
            dialog.save()
        self.assertTrue(copy.is_file())
        dialog.output = str(self.directory)
        source = self.directory / "sample.csv"
        source.write_text("id,x,y\n" + "a,1,2\n" * 50000)
        dialog.files = [str(source)]
        dialog.start()
        loop = QEventLoop()
        dialog.task.executed.connect(loop.quit)
        import time
        requested=[]
        def stop():
            if not requested:
                requested.append(time.perf_counter())
                dialog.stop()
        dialog.feedback.detail.connect(stop, Qt.QueuedConnection)
        timer = QTimer()
        timer.timeout.connect(loop.quit)
        timer.start(20000)
        loop.exec_()
        timer.stop()
        self.assertIsNone(dialog.task)
        print("Cancellation to event loop return (ms)",round((time.perf_counter()-requested[0])*1000,2))
        self.assertIn("Cancelled", dialog.status.text())
        self.assertLess(dialog.bar.value(), 100)
        self.assertFalse((self.directory / "sample_checked.csv").exists())
        report = json.loads((self.directory / "workflow-report.json").read_text())
        self.assertEqual(report["summary"]["cancelled"], 1)
        self.assertTrue(dialog.settings.isEnabled())

    def test_json_bad_crs_and_package(self):
        import processing
        from qgis.core import QgsProcessingException
        self.automation_provider()
        path = self.directory / "bad.json"
        document = json.loads((ROOT / "examples/points.json").read_text())
        document["steps"][0]["params"]["epsg"] = 4326
        path.write_text(json.dumps(document))
        args = dict(WORKFLOW=str(path), OUTPUT=str(self.directory))
        with self.assertRaises(QgsProcessingException):
            processing.run("surveytools:workflow", args)
        self.assertEqual([path], list(self.directory.iterdir()))
        damaged = self.directory / "invalid.gpkg"
        damaged.write_bytes(b"not a database")
        args.update(WORKFLOW=str(ROOT / "examples/batch_lengths.json"), FILES=[str(damaged)])
        with self.assertRaises(QgsProcessingException):
            processing.run("surveytools:workflow", args)
        report = json.loads((self.directory / "workflow-report.json").read_text())
        self.assertEqual([s["status"] for s in report["files"][0]["steps"]],
                         ["failed", "skipped", "skipped"])
        self.assertFalse((self.directory / "invalid_lengths.csv").exists())

    def test_background_editor(self):
        from survey_tools.workflow_dialog import WorkflowDialog
        from qgis.PyQt.QtCore import QEventLoop
        self.assertTrue(self.automation_provider())
        dialog = WorkflowDialog(None)
        self.addCleanup(dialog.deleteLater)
        for language, direction in ((1, Qt.RightToLeft), (0, Qt.LeftToRight)):
            dialog.language.setCurrentIndex(language)
            self.assertEqual(dialog.layoutDirection(), direction)
        path = str(ROOT / "examples/points.json")
        with patch("survey_tools.workflow_dialog.QFileDialog.getOpenFileName", return_value=(path, "")):
            dialog.open_file()
        self.assertEqual(dialog.path, path)
        dialog.output = str(self.directory)
        dialog.start()
        task = dialog.task
        dialog.start()
        self.assertIs(dialog.task, task)
        loop = QEventLoop()
        task.executed.connect(loop.quit)
        timer = QTimer()
        timer.timeout.connect(loop.quit)
        timer.start(20000)
        loop.exec_()
        timer.stop()
        self.assertIsNone(dialog.task)
        self.assertIn("Completed", dialog.status.text())
        self.assertEqual(dialog.bar.value(), 100)
        layer = self.project.addMapLayer(QgsVectorLayer(str(self.directory / "points.gpkg"), "points", "ogr"))
        self.assertEqual(layer.crs().authid(), "EPSG:4326")
        self.assertEqual({f["point_number"]: f.geometry().constGet().z() for f in layer.getFeatures()},
                         {101: 12.75, 102: 13.15, 103: -0.25})

    def run_services(self, areas, points, path, feedback=None):
        import processing
        from survey_tools.service_workflow import SurveyProvider
        registry = QgsApplication.processingRegistry()
        if not registry.providerById("surveytools"):
            provider = SurveyProvider()
            self.assertTrue(registry.addProvider(provider))
            self.addCleanup(registry.removeProvider, provider)
        return processing.run("surveytools:neighborhood_services", {
            "AREAS": areas, "SERVICES": points, "POPULATION": "population",
            "OUTPUT": str(path),
        }, feedback=feedback)

    def test_service_workflow(self):
        from survey_tools.community import count_services, indicators
        source = ROOT / "examples/neighborhood_services.gpkg"
        original = source.read_bytes()
        areas, points = [QgsVectorLayer(f"{source}|layername={name}", name, "ogr")
                         for name in ("neighborhoods", "schools")]
        manual = indicators(count_services(areas, points, self.dialog.t),
                            "population", "service_count", self.dialog.t)
        path = self.directory / "نتائج.gpkg"
        self.assertEqual(self.run_services(areas, points, path)["OUTPUT"], str(path))
        saved = QgsVectorLayer(str(path), "saved", "ogr")
        self.project.addMapLayer(saved,False)
        self.assertTrue(saved.isValid())
        self.assertEqual(saved.crs(), areas.crs())
        expected = {f["district"]: f for f in manual.getFeatures()}
        self.assertEqual(saved.featureCount(), 4)
        for row in saved.getFeatures():
            reference = expected.pop(row["district"])
            for field in ("population", "service_count", "area_km2", "pop_km2", "svc_10k"):
                self.assertEqual(row[field], reference[field])
            self.assertEqual(row["needs_review"], 0)
        self.assertFalse(expected)
        self.assertEqual(source.read_bytes(), original)

    def test_service_boundaries_and_cancellation(self):
        from qgis.core import QgsProcessingException, QgsProcessingFeedback
        areas = QgsVectorLayer("Polygon?crs=EPSG:4326&field=population:integer", "areas", "memory")
        points = QgsVectorLayer("Point?crs=EPSG:4326", "points", "memory")
        for x in (0, 1, 3):
            feature = QgsFeature(areas.fields())
            feature.setGeometry(QgsGeometry.fromRect(QgsRectangle(x, 0, x+1, 1)))
            feature["population"] = 100
            self.assertTrue(areas.dataProvider().addFeature(feature))
        point = QgsFeature()
        point.setGeometry(QgsGeometry.fromWkt("POINT (1 0.5)"))
        self.assertTrue(points.dataProvider().addFeature(point))
        path = self.directory / "review.gpkg"
        feedback = QgsProcessingFeedback()
        feedback.progressChanged.connect(lambda value: feedback.cancel() if value >= 35 else None)
        with self.assertRaises(QgsProcessingException):
            self.run_services(areas, points, path, feedback)
        self.assertFalse(path.exists())
        self.run_services(areas, points, path)
        data = path.read_bytes()
        with self.assertRaises(QgsProcessingException):
            self.run_services(areas, points, path)
        self.assertEqual(path.read_bytes(), data)
        saved = QgsVectorLayer(str(path), "saved", "ogr")
        self.project.addMapLayer(saved,False)
        self.assertEqual({f.geometry().boundingBox().xMinimum(): f["needs_review"]
                          for f in saved.getFeatures()}, {0: 1, 1: 1, 3: 0})
        self.assertNotIn("needs_review", areas.fields().names())
        # Move the service inside two overlapping interiors, away from all edges.
        overlap = QgsFeature(areas.fields())
        overlap.setGeometry(QgsGeometry.fromRect(QgsRectangle(0.25, 0, 1.25, 1)))
        overlap["population"] = 100
        self.assertTrue(areas.dataProvider().addFeature(overlap))
        self.assertTrue(points.dataProvider().changeGeometryValues({
            point.id(): QgsGeometry.fromWkt("POINT (0.5 0.5)")}))
        another = self.directory / "overlap.gpkg"
        self.run_services(areas, points, another)
        second = QgsVectorLayer(str(another), "second", "ogr")
        self.project.addMapLayer(second,False)
        self.assertEqual({f.geometry().boundingBox().xMinimum(): f["needs_review"]
                          for f in second.getFeatures()}, {0: 1, 0.25: 1, 1: 0, 3: 0})
        points.setCrs(QgsCoordinateReferenceSystem())
        invalid = self.directory / "invalid.gpkg"
        with self.assertRaises(QgsProcessingException):
            self.run_services(areas, points, invalid)
        self.assertFalse(invalid.exists())

    def test_neighborhood_services(self):
        from qgis.core import NULL
        path = ROOT / "examples/neighborhood_services.gpkg"
        def load(name):
            layer = QgsVectorLayer(f"{path}|layername={name}", name, "ogr")
            self.assertTrue(layer.isValid())
            return self.project.addMapLayer(layer)

        areas, schools = load("neighborhoods"), load("schools")
        for language in (0, 1):
            self.dialog.language.setCurrentIndex(language)
            self.dialog.task.setCurrentIndex(17)
            self.dialog.layer.setLayer(areas)
            self.dialog.services.setLayer(schools)
            self.dialog.button.click()
            counted = self.dialog.layer.currentLayer()
            self.assertNotEqual(counted, areas, self.dialog.report.toPlainText())
            self.dialog.task.setCurrentIndex(18)
            self.dialog.button.click()
            result = self.dialog.layer.currentLayer()
            self.assertNotEqual(result, counted, self.dialog.report.toPlainText())
            rows = {f["district"]: f for f in result.getFeatures()}
            expected = {"A": (2, 10000, 2), "B": (0, 5000, 0),
                        "C": (1, NULL, NULL), "D": (1, 0, NULL)}
            self.assertEqual(set(rows), set(expected))
            for key, (count, density, rate) in expected.items():
                row = rows[key]
                self.assertEqual(row["service_count"], count)
                self.assertAlmostEqual(row["area_km2"], 1, places=6)
                if density == NULL:
                    self.assertEqual(row["pop_km2"], NULL)
                else:
                    self.assertAlmostEqual(row["pop_km2"], density, delta=0.01)
                self.assertEqual(row["svc_10k"], rate)
        self.assertNotIn("service_count", areas.fields().names())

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
        info = subprocess.check_output([pdf_program("pdfinfo"), str(path)], env={**os.environ, "LC_ALL": "C"}, text=True)
        self.assertRegex(info, r"(?m)^Pages:\s+1$")
        prefix = self.directory / "rendered-map"
        subprocess.run([pdf_program("pdftoppm"), "-singlefile", "-scale-to", "900", "-png",
                        str(path), str(prefix)], check=True)
        from qgis.PyQt.QtGui import QImage
        image = QImage(str(prefix.with_suffix(".png")))
        self.assertFalse(image.isNull())
        self.assertTrue(any(image.pixelColor(x, y).lightness() < 245
                            for y in range(image.height()) for x in range(image.width())),
                        "Exported map is blank")

    def test_resection_dialog_direction(self):
        for language, direction in ((0, Qt.RightToLeft), (1, Qt.LeftToRight)):
            with self.subTest(language=language):
                self.dialog.language.setCurrentIndex(language)
                self.assertEqual(self.dialog.layoutDirection(), direction)
                seen = []
                def inspect_dialog():
                    dialog = QApplication.activeModalWidget()
                    table = dialog.findChild(QTableWidget)
                    seen.append((dialog.layoutDirection(), table.layoutDirection()))
                    dialog.reject()
                self.dialog.task.setCurrentIndex(7)
                QTimer.singleShot(0, inspect_dialog)
                self.dialog.button.click()
                self.assertEqual(seen, [(direction, Qt.LeftToRight)])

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

    def test_repeat_survey_dialog(self):
        self.project.setCrs(QgsCoordinateReferenceSystem("EPSG:32635"))
        self.dialog.task.setCurrentIndex(9)

        def enter_files():
            dialog = QApplication.activeModalWidget()
            for picker, name in zip(dialog.findChildren(QgsFileWidget), ("survey_points", "revisit_points")):
                picker.setFilePath(str(ROOT / "examples" / (name + ".csv")))
            dialog.accept()

        QTimer.singleShot(0, enter_files)
        self.assertIn("Exceeds tolerance: 1", self.dialog.execute())
        layer, = self.project.mapLayersByName("Compare repeat surveys")
        statuses = {f["point_number"]: f["status"] for f in layer.getFeatures()}
        self.assertEqual(statuses, {101: "within", 102: "review", 103: "missing", 104: "new"})
        self.assertEqual(len(layer.renderer().categories()), 4)

    def test_traverse_dialog(self):
        self.project.setCrs(QgsCoordinateReferenceSystem("EPSG:32636"))
        self.dialog.task.setCurrentIndex(10)

        def enter_legs():
            dialog = QApplication.activeModalWidget()
            for edit, value in zip(dialog.findChildren(QLineEdit, options=Qt.FindDirectChildrenOnly),
                                   ("500000", "3000000", "0")):
                edit.setText(value)
            dialog.findChild(QPlainTextEdit).setPlainText("A,90,100\nB,90,101\nC,90,100\nD,90,100")
            dialog.accept()

        QTimer.singleShot(0, enter_legs)
        self.assertIn("Perimeter (m) = 401", self.dialog.execute())
        layer, = self.project.mapLayersByName("Adjust closed traverse")
        legs = {f["from_id"]: f for f in layer.getFeatures()}
        self.assertAlmostEqual(legs["A"]["corr_e"], -100 / 401)
        self.assertAlmostEqual(legs["D"]["raw_end_e"], 500001)
        self.assertEqual(legs["D"].geometry().asPolyline()[-1], QgsPointXY(500000, 3000000))

    def sample_layer(self, kind, wkts):
        layer = QgsVectorLayer(kind + "?crs=EPSG:32636", "fixture", "memory")
        for wkt in wkts:
            f = QgsFeature()
            f.setGeometry(QgsGeometry.fromWkt(wkt))
            self.assertTrue(layer.dataProvider().addFeatures([f])[0])
        self.project.addMapLayer(layer)
        self.dialog.layer.setLayer(layer)
        return layer

    def field_result(self, index, *values):
        self.dialog.task.setCurrentIndex(index)
        with patch("survey_tools.field_geometry.QInputDialog.getDouble",
                   side_effect=[(v, True) for v in values]):
            self.dialog.run()
        layers = self.project.mapLayersByName(self.dialog.task.currentText())
        self.assertEqual(len(layers), 1, self.dialog.report.toPlainText())
        return list(layers[0].getFeatures())

    def test_alignment_stations(self):
        layer = self.sample_layer("LineString", ["LINESTRING(0 0,0 10,10 10)",
                                                  "LINESTRING(0 0,0 3)"])
        first = next(layer.getFeatures())
        layer.selectByIds([first.id()])
        points = self.field_result(11, 10)
        self.assertEqual([p["chain_m"] for p in points], [0, 10, 20])
        self.assertEqual(points[1].geometry().asPoint(), QgsPointXY(0, 10))

    def test_station_interval_at_decimal_endpoint(self):
        self.sample_layer("LineString", ["LINESTRING(0 0,0.9 0,0.9 0)"])
        rows = self.field_result(11, .3)
        self.assertEqual([r["chain_m"] for r in rows], [0, .3, .6, .9])
        self.assertEqual(rows[-1].geometry().asPoint(), QgsPointXY(.9, 0))

    def test_segment_azimuths(self):
        self.sample_layer("MultiLineString", ["MULTILINESTRING((0 0,3 4),(2 2,1 2))"])
        rows = self.field_result(12)
        self.assertEqual([r["part_no"] for r in rows], [1, 2])
        self.assertEqual(rows[0]["length_m"], 5)
        self.assertAlmostEqual(rows[0]["azimuth_deg"], 36.86989765)
        self.assertEqual(rows[1]["azimuth_deg"], 270)

    def test_corner_schedule(self):
        self.sample_layer("Polygon", ["POLYGON((0 0,10 0,10 10,0 10,0 0),(1 1,1 2,2 1,1 1))"])
        rows = self.field_result(13)
        self.assertEqual([r["ring_no"] for r in rows], [1]*4 + [2]*3)
        self.assertEqual(rows[-1]["easting"], 2)

    def test_stakeout(self):
        self.sample_layer("Point", ["POINT(10 20)"])
        row, = self.field_result(14, 90, 25)
        self.assertEqual(row.geometry().asPoint(), QgsPointXY(35, 20))

    def test_chainage_and_offset(self):
        self.sample_layer("LineString", ["LINESTRING(0 0,10 0,10 10)"])
        row, = self.field_result(15, 12, 4)
        self.assertEqual((row["chain_m"], row["offset_m"]), (14, 2))
        self.assertEqual(row.geometry().asPoint(), QgsPointXY(10, 4))

    def test_signed_grades(self):
        self.sample_layer("LineStringZ", ["LINESTRING Z(0 0 15,3 4 14)"])
        row, = self.field_result(16)
        self.assertEqual((row["run_m"], row["rise_m"], row["grade_pct"]), (5, -1, -20))

    def test_grade_rejects_missing_z(self):
        self.sample_layer("LineString", ["LINESTRING(0 0,3 4)"])
        self.dialog.task.setCurrentIndex(16)
        self.dialog.run()
        self.assertIn("finite Z", self.dialog.report.toPlainText())
        self.assertFalse(self.project.mapLayersByName(self.dialog.task.currentText()))

    def test_longitude_bounds_and_projected_metres(self):
        path = self.directory / "longitude.csv"
        for x in (-180.001, 180.001):
            path.write_text(f"id,x,y\nA,{x},30")
            with self.assertRaisesRegex(ValueError, "line 2"):
                import_points(path, self.crs, self.dialog.t)
            grid = QgsCoordinateReferenceSystem("EPSG:32635")
            self.assertEqual(import_points(path, grid, self.dialog.t).featureCount(), 1)
        path.write_text("id,x,y\nA,180,90\nB,-180,-90")
        self.assertEqual(import_points(path, self.crs, self.dialog.t).featureCount(), 2)

    def test_geographic_csv_bounds(self):
        path = self.directory / "latitude.csv"
        path.write_text("id,x,y\nA,31,91")
        with self.assertRaisesRegex(ValueError, "line 2"):
            import_points(path, self.crs, self.dialog.t)
        projected = QgsCoordinateReferenceSystem("EPSG:32635")
        self.assertEqual(import_points(path, projected, self.dialog.t).featureCount(), 1)

    def test_population_reference_and_invalid_counts(self):
        from survey_tools.community import indicators
        layer = QgsVectorLayer("Polygon?crs=EPSG:4326&field=pop:double&field=n:double", "area", "memory")
        feature = QgsFeature(layer.fields())
        feature.setGeometry(QgsGeometry.fromWkt("POLYGON((0 0,1 0,1 1,0 1,0 0))"))
        feature.setAttributes([25000, 3])
        self.assertTrue(layer.dataProvider().addFeatures([feature])[0])
        result = indicators(layer, "pop", "n", self.dialog.t)
        row = next(result.getFeatures())
        self.assertAlmostEqual(row["pop_km2"], 25000 / 12308.77836147, places=8)
        self.assertAlmostEqual(row["svc_10k"], 1.2)
        fid = next(layer.getFeatures()).id()
        for invalid in (-1, 1.5):
            self.assertTrue(layer.dataProvider().changeAttributeValues({fid: {1: invalid}}))
            with self.assertRaises(ValueError):
                indicators(layer, "pop", "n", self.dialog.t)

    def test_invalid_parcel(self):
        self.sample_layer("Polygon", ["POLYGON((0 0,10 10,0 10,10 0,0 0))"])
        self.dialog.task.setCurrentIndex(13)
        self.dialog.run()
        self.assertFalse(self.project.mapLayersByName(self.dialog.task.currentText()))
        self.assertIn("Invalid", self.dialog.report.toPlainText())

    def test_real_missing_theme_resource(self):
        from survey_tools import plugin
        from qgis.PyQt.QtGui import QIcon
        from qgis.core import QgsApplication
        missing = "/survey_tools_no_such_theme_resource_f77.svg"
        self.assertTrue(QgsApplication.getThemeIcon(missing).isNull())
        actual = plugin.atlas_icon(missing).pixmap(32, 32)
        expected = QIcon(str(Path(plugin.__file__).with_name("icon.png"))).pixmap(32, 32)
        self.assertFalse(actual.isNull())
        self.assertEqual(actual.toImage(), expected.toImage())

    def test_stable_actions_and_missing_icon(self):
        from survey_tools.plugin import atlas_icon
        from qgis.PyQt.QtGui import QIcon
        d = self.dialog
        d.task.insertItem(0, "Extra", "future_action")
        d.task.removeItem(d.task.findData("import_xy"))
        d.task.setCurrentIndex(d.task.findData("count_layers"))
        self.assertTrue(d.execute())
        d.language.setCurrentIndex(0)
        self.assertEqual(d.task.currentData(), "count_layers")
        self.assertTrue(d.execute())
        from survey_tools.field_geometry import field_key
        self.assertEqual(field_key(4), "locate")
        with self.assertRaises(ValueError):
            field_key(-1)
        d.task.insertItem(0, "Locate", "locate")
        d.task.setCurrentIndex(0)
        d.layer.setEnabled(False)
        with patch("survey_tools.plugin.run_field_tool") as run:
            d.execute()
            self.assertEqual(run.call_args.args[1], "locate")
        d.task.addItem("Unknown", "unregistered")
        d.task.setCurrentIndex(d.task.findData("unregistered"))
        with self.assertRaises(ValueError):
            d.execute()
        with patch("survey_tools.plugin.QgsApplication.getThemeIcon", return_value=QIcon()):
            self.assertFalse(atlas_icon().isNull())

    def test_batch_insert_receipts(self):
        from survey_tools.operations import write_batch
        from survey_tools.point_import import survey_layer, insert
        from unittest.mock import Mock
        for response in [(False, []), (True, [1])]:
            provider = Mock()
            provider.addFeatures.return_value = response
            with self.assertRaisesRegex(ValueError,"8–10"):
                write_batch(provider, [1,2], [8,10], self.dialog.t)
            with self.assertRaisesRegex(RuntimeError,"2049–2050"):
                insert(provider, [1,2], 2050)
        path = self.directory / "numbered.csv"
        path.write_text("point_number,easting,northing,elevation\n" +
                        "".join(f"{i:05d},10,20,0\n" for i in range(1,2051)))
        layer = survey_layer(path,32636,preserve_text=True)
        self.assertEqual(layer.featureCount(),2050)
        self.assertEqual(next(layer.getFeatures())["point_number"],"00001")

    def test_all_labels_and_direction(self):
        for language, direction in ((0, Qt.RightToLeft), (1, Qt.LeftToRight)):
            self.dialog.language.setCurrentIndex(language)
            self.assertEqual(self.dialog.layoutDirection(), direction)
            self.assertEqual(self.dialog.task.count(), 19)
            for index in range(19):
                self.dialog.task.setCurrentIndex(index)
                self.assertTrue(self.dialog.hint.text().strip())
                self.assertEqual(any("ء" <= c <= "ي" for c in self.dialog.task.currentText()), language == 0)

    def test_invalid_csv(self):
        source = self.directory / "broken.csv"
        source.write_text("id,x,y\nA,nan,2")
        with self.assertRaisesRegex(ValueError, "line 2"):
            import_points(source, self.crs, self.dialog.t)


if __name__ == "__main__":
    unittest.main(verbosity=2)
