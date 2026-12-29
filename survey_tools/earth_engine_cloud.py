"""Opt-in Earth Engine Drive exports. Never retry a submission automatically."""
import json
import re
import secrets
from pathlib import Path
from threading import Lock
from time import monotonic, sleep

from .resilience import monitored
from qgis.core import (QgsProcessingAlgorithm, QgsProcessingException,
                       QgsProcessingOutputFile, QgsProcessingParameterBoolean, QgsProcessingContext, QgsProcessingParameterEnum,
                       QgsProcessingParameterFile, QgsProcessingParameterFolderDestination,
                       QgsProcessingParameterNumber, QgsProcessingParameterString)

from .earth_engine import DATASET, YEARS, prepare_task
from .geo_resume import atomic
from .geo_store import GeoError
from .service_workflow import check_cancelled, label

_LOCK = Lock()
FINAL = {"COMPLETED", "FAILED", "CANCELLED"}


def sdk():
    try:
        import ee
    except ImportError:
        raise GeoError("Install earthengine-api in QGIS Python / ثبّت مكتبة Earth Engine") from None
    return ee


def drive_task(ee, spec):
    year = spec["year"]
    images = ee.ImageCollection(DATASET).filterDate(f"{year}-01-01", f"{year+1}-01-01")
    if images.size().getInfo() != 1:
        raise GeoError("Expected one GPW epoch")
    image = images.first().select("population_count")
    native = image.projection().getInfo()
    prefix = spec.get("drive_prefix") or Path(spec["expected_file"]).stem
    return ee.batch.Export.image.toDrive(
        image=image.toFloat().unmask(value=-9999, sameFootprint=False),
        description=prefix, fileNamePrefix=prefix,
        region=ee.Geometry.Rectangle(spec["bounds"], "EPSG:4326", False),
        crs=native["crs"], crsTransform=native["transform"], maxPixels=100000000,
        fileFormat="GeoTIFF", formatOptions={"noData": -9999})


def track(ee, path, record, seconds, feedback):
    deadline = monotonic() + seconds
    failures = 0
    while True:
        check_cancelled(feedback)
        try:
            status = ee.data.getTaskStatus(record["task_id"])[0]
            state = status["state"]
        except Exception:
            failures += 1
            if failures >= 3:
                raise GeoError("Status unavailable. Resume by task ID / استأنف برقم المهمة") from None
        else:
            failures = 0
            if state not in FINAL | {"READY", "RUNNING", "CANCEL_REQUESTED"}:
                raise GeoError("Unknown task. Check the project and task ID")
            if state != record["state"]:
                record["state"] = state
                atomic(path, record)
                feedback.pushInfo(state)
            if state in FINAL:
                if state != "COMPLETED":
                    raise GeoError("Earth Engine " + state + ". Inspect the Tasks panel.")
                return status.get("description")
        if monotonic() >= deadline:
            feedback.pushWarning("Monitoring paused. Resume by task ID / استأنف برقم المهمة")
            return
        until = min(deadline, monotonic() + 10)
        while monotonic() < until:
            check_cancelled(feedback)
            sleep(max(0, min(.25, until-monotonic())))


def execute(mode, project, areas, year, task_id, dest, seconds, context, feedback, download=False, original=None):
    if not re.fullmatch(r"[a-z][a-z0-9-]{4,28}[a-z0-9]", project):
        raise GeoError("Enter a Google Cloud project ID / أدخل معرّف المشروع")
    if (mode == 3 and not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", task_id)) or (mode != 3 and task_id):
        raise GeoError("Use a task ID only for monitoring")
    if dest.exists():
        raise GeoError("Choose a new output folder / اختر مجلدًا جديدًا")
    check_cancelled(feedback)
    ee = sdk()
    if mode == 1:
        ee.Authenticate(auth_mode="localhost:0", quiet=False)
    ee.Initialize(project=project)
    check_cancelled(feedback)
    if mode == 4:
        from .earth_engine import area_bounds
        from .ghsl_native import fetch
        if year != 2020:
            raise GeoError("GHSL mode requires 2020")
        def check():
            check_cancelled(feedback)
        bounds,report = area_bounds(areas,context,check)
        from .geo_store import filehash
        if filehash(areas,check) != report["sha256"]:
            raise GeoError("Boundary file changed")
        return fetch(ee,dest,bounds,check)
    path = dest/"status.json"
    record = dict(project=project, state="CONNECTED", task_id=task_id)
    if mode == 2:
        prepare_task(areas, dest, year, context, lambda: check_cancelled(feedback))
        manifest = dest/"task.json"
        spec = json.loads(manifest.read_text(encoding="utf-8"))
        if download:
            spec["drive_prefix"] = Path(spec["expected_file"]).stem + "_" + secrets.token_hex(12)
            spec["project"] = project
        task = drive_task(ee, spec)
        check_cancelled(feedback)
        record.update(state="SUBMITTING", expected_file=spec["expected_file"])
        atomic(path, record)
        spec["submitted"] = None
        atomic(manifest, spec)
        try:
            task.start()
        except Exception:
            record["state"] = "SUBMISSION_UNCONFIRMED"
            atomic(path, record)
            raise GeoError("Submission unconfirmed. Check Earth Engine Tasks before retrying.") from None
        feedback.pushInfo("Earth Engine task ID " + task.id)
        record.update(task_id=task.id, state="SUBMITTED")
        atomic(path, record)
        spec.update(submitted=True, task_id=task.id)
        atomic(manifest, spec)
    else:
        if download:
            if not original or original.stat().st_size > 65536:
                raise GeoError("Select the original task.json")
            spec = json.loads(original.read_text(encoding="utf-8"))
            if spec.get("task_id") != task_id or spec.get("project") != project or not spec.get("drive_prefix"):
                raise GeoError("Select the matching download-enabled task.json")
        dest.mkdir()
        record["state"] = "MONITORING" if mode == 3 else "CONNECTED"
        atomic(path, record)
    if mode in (2, 3):
        description = track(ee, path, record, seconds, feedback)
        if download and record["state"] == "COMPLETED":
            from .earth_drive import retrieve
            try:
                record["download"] = retrieve(ee, spec, description, dest, context,
                                              lambda: check_cancelled(feedback))
            except (GeoError, QgsProcessingException):
                raise
            except Exception:
                raise GeoError("Drive download failed. Check Drive API and permissions, then resume.") from None
            atomic(path, record)
            return dict(OUTPUT=str(dest), STATUS=str(path), GRID=str(dest/record["download"]["file"]))
    return dict(OUTPUT=str(dest), STATUS=str(path))


class EarthEngineCloud(QgsProcessingAlgorithm):
    def name(self):
        return "earth_engine_cloud"

    def displayName(self):
        return label("Earth Engine GHSL download, GPW to Drive and task monitor", "تنزيل GHSL وتصدير GPW ومتابعة مهام Earth Engine")

    def groupId(self):
        return "globalatlas"

    def group(self):
        return label("Global atlas data", "بيانات الأطلس العالمي")

    def createInstance(self):
        return EarthEngineCloud()

    def shortHelpString(self):
        return label("Sign in once on the desktop. Submit sends the snapped extent and epoch to Google. "
                     "Cancel stops local monitoring only. Resume with the ID from status.json in a new folder.",
                     "سجّل الدخول مرة واحدة. الإرسال يشارك النطاق والسنة مع Google. الإلغاء يوقف المتابعة المحلية فقط. استأنف بالمعرّف في مجلد جديد.")

    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterEnum("MODE", label("Action", "الإجراء"), options=[
            "Check connection / فحص الاتصال", "Google sign-in / تسجيل الدخول",
            "Submit to Drive and monitor / تصدير ومتابعة", "Monitor existing ID / متابعة مهمة",
            "GHSL 2020 direct GeoTIFF / تنزيل GHSL 2020 مباشرة"], defaultValue=0))
        self.addParameter(QgsProcessingParameterString("PROJECT", label("Google Cloud project ID", "معرّف المشروع")))
        self.addParameter(QgsProcessingParameterFile("AREAS", label("4B polygons for submission", "مضلعات التصدير"), optional=True))
        self.addParameter(QgsProcessingParameterEnum("YEAR", label("Year", "السنة"), options=list(map(str, YEARS)), defaultValue=4))
        self.addParameter(QgsProcessingParameterString("TASK_ID", label("Existing task ID", "رقم المهمة السابقة"), optional=True))
        self.addParameter(QgsProcessingParameterBoolean("DOWNLOAD", label("Download and load GPW after completion", "تنزيل وفتح الشبكة بعد الاكتمال"), defaultValue=False))
        self.addParameter(QgsProcessingParameterFile("ORIGINAL", label("Original task.json for resumed download", "ملف المهمة الأصلي لاستئناف التنزيل"), optional=True))
        self.addOutput(QgsProcessingOutputFile("GRID", "GeoTIFF"))
        self.addParameter(QgsProcessingParameterNumber("WAIT", label("Monitor seconds", "مدة المتابعة بالثواني"),
                          type=QgsProcessingParameterNumber.Integer, defaultValue=600, minValue=0, maxValue=86400))
        self.addParameter(QgsProcessingParameterFolderDestination("OUTPUT", label("New folder", "مجلد جديد")))
        self.addOutput(QgsProcessingOutputFile("STATUS", "JSON"))

    @monitored
    def processAlgorithm(self, parameters, context, feedback):
        def value(name):
            return self.parameterAsString(parameters, name, context).strip()
        if not _LOCK.acquire(blocking=False):
            raise QgsProcessingException("An Earth Engine action is already running")
        try:
            mode = self.parameterAsEnum(parameters, "MODE", context)
            source = self.parameterAsFile(parameters, "AREAS", context)
            if mode in (2,4) and not source:
                raise GeoError("Select 4B polygons for submission")
            original = self.parameterAsFile(parameters, "ORIGINAL", context)
            download = self.parameterAsBool(parameters, "DOWNLOAD", context)
            if download and mode not in (2,3,4):
                raise GeoError("Download requires submission or monitoring")
            result = execute(mode, value("PROJECT"), Path(source),
                           YEARS[self.parameterAsEnum(parameters, "YEAR", context)], value("TASK_ID"),
                           Path(self.parameterAsString(parameters, "OUTPUT", context)),
                           self.parameterAsInt(parameters, "WAIT", context), context.transformContext(), feedback, download,
                           Path(original) if original else None)
            if "GRID" in result and context.project() is not None:
                context.addLayerToLoadOnCompletion(result["GRID"], QgsProcessingContext.LayerDetails(
                    "GHSL 2020" if mode == 4 else "GPW", context.project(), "GRID"))
            return result
        except QgsProcessingException:
            raise
        except GeoError as exc:
            message = str(exc)
        except Exception:
            message = "Check Earth Engine authentication, project permissions and output folder / راجع المصادقة والصلاحيات والمجلد"
        finally:
            _LOCK.release()
        raise QgsProcessingException(message)
