"""Prepare an Earth Engine Code Editor task locally. No credentials or uploads."""
import json
import math
from pathlib import Path

from .resilience import monitored
from qgis.core import (QgsProcessingAlgorithm, QgsProcessingException,
                       QgsProcessingOutputFile, QgsProcessingParameterEnum,
                       QgsProcessingParameterFile, QgsProcessingParameterFolderDestination)

from .geo_import import crs, vector
from .geo_reference import conversion
from .geo_store import GeoError, filehash
from .pages import collection
from .service_workflow import check_cancelled, label
from .thematic import plan

YEARS = (2000, 2005, 2010, 2015, 2020)
DATASET = "CIESIN/GPWv411/GPW_Population_Count"


def prepare_task(areas, destination, year, context, check):
    if year not in YEARS or destination.exists():
        raise GeoError("Choose a supported epoch and a new folder")
    coords,report = area_bounds(areas,context,check)
    w,s,e,n = coords
    x, y = math.floor(w*120), math.floor(s*120)
    a, b = math.ceil(e*120), math.ceil(n*120)
    if (a-x)*(b-y) > 100000000:
        raise GeoError("Select a smaller region for Earth Engine")
    bounds = [v/120 for v in (x,y,a,b)]
    prefix = f"ee_gpw_v4_population_count_rev11_{year}_30_sec"
    script = f"""// Review the bounding box before starting a Google Drive task.
var region = ee.Geometry.Rectangle({json.dumps(bounds)}, 'EPSG:4326', false);
var images = ee.ImageCollection('{DATASET}')
    .filterDate('{year}-01-01', '{year+1}-01-01');
if (images.size().getInfo() !== 1) throw new Error('Expected one GPW epoch');
var counts = images.first().select('population_count');
var nativeGrid = counts.projection().getInfo();
Export.image.toDrive({{
  image: counts.toFloat().unmask({{value: -9999, sameFootprint: false}}),
  description: '{prefix}', fileNamePrefix: '{prefix}',
  region: region, crs: nativeGrid.crs, crsTransform: nativeGrid.transform,
  maxPixels: 100000000, fileFormat: 'GeoTIFF', formatOptions: {{noData: -9999}}
}});
"""
    with collection(destination, check) as stage:
        js = stage/"export.js"
        js.write_text(script, encoding="utf-8")
        if filehash(areas, check) != report["sha256"]:
            raise GeoError("Boundary input changed")
        receipt = dict(dataset=DATASET, year=year, bounds=bounds, submitted=False,
                       input_sha256=report["sha256"], script_sha256=filehash(js, check),
                       expected_file=prefix+".tif", band="population_count", units="people/cell")
        (stage/"task.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")


class EarthEngineTask(QgsProcessingAlgorithm):
    def name(self):
        return "earth_engine_gpw"

    def displayName(self):
        return label("Prepare Earth Engine GPW export", "تجهيز تصدير GPW من Earth Engine")

    def groupId(self):
        return "globalatlas"

    def group(self):
        return label("Global atlas data", "بيانات الأطلس العالمي")

    def createInstance(self):
        return EarthEngineTask()

    def shortHelpString(self):
        return label("Review export.js in Earth Engine Code Editor. Start the Drive task there. "
                     "Import the resulting GeoTIFF as COUNT_GRID. This tool only writes local files.",
                     "راجع export.js في محرر Earth Engine وشغّل مهمة Drive هناك. استورد الملف الناتج في COUNT_GRID. لا يتم رفع أي بيانات هنا.")

    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterFile("AREAS", label("4B polygons", "مضلعات 4B")))
        self.addParameter(QgsProcessingParameterEnum("YEAR", label("Year", "السنة"),
                          options=list(map(str, YEARS)), defaultValue=4))
        self.addParameter(QgsProcessingParameterFolderDestination("OUTPUT", label("New folder", "مجلد جديد")))
        self.addOutput(QgsProcessingOutputFile("SCRIPT", "JavaScript"))
        self.addOutput(QgsProcessingOutputFile("JSON", "JSON"))

    @monitored
    def processAlgorithm(self, parameters, context, feedback):
        dest = Path(self.parameterAsString(parameters, "OUTPUT", context))
        try:
            prepare_task(Path(self.parameterAsFile(parameters, "AREAS", context)), dest,
                         YEARS[self.parameterAsEnum(parameters, "YEAR", context)],
                         context.transformContext(), lambda: check_cancelled(feedback))
        except (ValueError, KeyError, IndexError, RuntimeError, OSError) as exc:
            raise QgsProcessingException(str(exc)) from exc
        return dict(OUTPUT=str(dest), SCRIPT=str(dest/"export.js"), JSON=str(dest/"task.json"))


def area_bounds(areas,context,check):
    report = plan(areas, check=check)
    if report["selected"] != "boundaries":
        raise GeoError("Select audited 4B polygons")
    layer = vector(areas, {}, check)
    box = layer.extent()
    if layer.crs() != crs(4326):
        op = conversion(layer.crs(), crs(4326), context, {})
        box = op.transformBoundingBox(box)
        if op.fallbackOperationOccurred():
            raise GeoError("Approximate region transform refused")
    w, s, e, n = box.xMinimum(), box.yMinimum(), box.xMaximum(), box.yMaximum()
    if not (-180 <= w < e <= 180 and -90 <= s < n <= 90 and e-w <= 180):
        raise GeoError("Invalid bounds or dateline crossing")
    return (w,s,e,n),report
