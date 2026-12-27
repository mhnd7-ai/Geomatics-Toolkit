"""Render all three display copies and check area round trips for 192 synthetic boxes."""
from qgis.core import QgsGeometry,QgsRectangle,QgsMapSettings,QgsMapRendererSequentialJob,QgsPointXY
from qgis.PyQt.QtCore import QSize
from qgis.PyQt.QtGui import QColor
from survey_tools.globe_window import Dialog
from survey_tools.globe_data import record
from survey_tools.globe_wrap import capture
from survey_tools.geo_import import crs
from qgis.core import QgsCoordinateTransform,QgsCoordinateTransformContext
def render_checks(tmp):
    d=Dialog(None, False, tmp)
    d.show()
    try:
        shape=QgsGeometry.fromRect(QgsRectangle(-176,1,-174,3))
        d.set_entries([record(shape,'local','custom',1,'v','r','Area')])
        for center in (-175,185,-535):
            settings=QgsMapSettings()
            settings.setDestinationCrs(crs(4326))
            settings.setOutputSize(QSize(300,300))
            settings.setBackgroundColor(QColor('white'))
            settings.setExtent(QgsRectangle(center-3,-1,center+3,5))
            settings.setLayers(d.map.layers)
            job=QgsMapRendererSequentialJob(settings)
            job.start()
            job.waitForFinished()
            col=job.renderedImage().pixelColor(150,150)
            print("E3 pixel", center, col.name(), flush=True)
            assert col!=QColor("white")
        for code in (3413,3031):
            c=QgsCoordinateTransformContext()
            fwd=QgsCoordinateTransform(crs(4326),crs(code),c)
            inv=QgsCoordinateTransform(crs(code),crs(4326),c)
            errors=[]
            for lon in range(-180,180,15):
                for lat in (70,80,85,89):
                    p=fwd.transform(QgsPointXY(lon,lat if code==3413 else -lat))
                    g=QgsGeometry.fromRect(QgsRectangle(p.x()-20000,p.y()-20000,p.x()+20000,p.y()+20000))
                    out=capture(g,code,inv)
                    assert not int(out.transform(fwd))
                    errors.append(abs(out.area()/g.area()-1))
            print("E3 polar", code, len(errors), max(errors), flush=True)
            assert max(errors) < 0.0001
    finally:
        d.close()
        d.dispose()
