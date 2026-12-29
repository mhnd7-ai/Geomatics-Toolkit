"""Processing provider bridge for file-based workflows."""

from pathlib import Path

from .resilience import monitored
from qgis.core import (
    QgsProcessingAlgorithm,
    QgsProcessingContext,
    QgsProcessingException,
    QgsProcessingParameterBoolean,
    QgsProcessingParameterMultipleLayers,
    QgsProcessing,
    QgsProcessingOutputFile,
    Qgis,
    QgsProcessingParameterFile,
    QgsProcessingParameterFolderDestination,
)

from .automation import Host, crs_check
from .service_workflow import label
from .batch import run_batch


class WorkflowAlgorithm(QgsProcessingAlgorithm):
    def name(self):
        return "workflow"

    def displayName(self):
        return label("Run JSON workflow", "تشغيل سير عمل JSON")

    def shortHelpString(self):
        return label(
            "Use a saved JSON workflow and a fresh output folder. For $input templates, "
            "select files or a folder. Review workflow-report.json for each step.",
            "اختر ملف JSON ومجلد نتائج جديد. لقوالب $input اختر ملفات أو مجلدًا. "
            "راجع تفاصيل الخطوات في workflow-report.json.",
        )

    def createInstance(self):
        return WorkflowAlgorithm()

    def initAlgorithm(self, config=None):
        self.addParameter(
            QgsProcessingParameterFile(
                "WORKFLOW", label("Workflow", "سير العمل"), extension="json"
            )
        )
        self.addParameter(
            QgsProcessingParameterMultipleLayers(
                "FILES",
                label("Batch files", "ملفات الدفعة"),
                QgsProcessing.TypeFile,
                optional=True,
            )
        )
        self.addParameter(
            QgsProcessingParameterFile(
                "FOLDER",
                label("Or input folder", "أو مجلد المدخلات"),
                behavior=Qgis.ProcessingFileParameterBehavior.Folder,
                optional=True,
            )
        )
        self.addParameter(
            QgsProcessingParameterBoolean(
                "CONTINUE",
                label("Continue after errors", "متابعة بعد الخطأ"),
                defaultValue=True,
            )
        )
        self.addOutput(
            QgsProcessingOutputFile(
                "REPORT", label("Execution report", "تقرير التنفيذ")
            )
        )
        self.addParameter(
            QgsProcessingParameterFolderDestination(
                "OUTPUT", label("Existing output folder", "مجلد النتائج الموجود")
            )
        )

    @monitored
    def processAlgorithm(self, parameters, context, feedback):
        path = Path(self.parameterAsFile(parameters, "WORKFLOW", context)).resolve()
        destination = self.parameterAsString(parameters, "OUTPUT", context)
        if not destination:
            raise QgsProcessingException(
                label("Select an output folder", "اختر مجلد النتائج")
            )
        output = Path(destination).resolve()
        options = dict(
            registry=Host(QgsProcessingContext(), feedback).registry(),
            crs_check=crs_check,
        )
        files = [p for p in self.parameterAsFileList(parameters, "FILES", context) if p]
        folder = self.parameterAsFile(parameters, "FOLDER", context)
        keep_going = self.parameterAsBool(parameters, "CONTINUE", context)

        size = 0

        def started(count):
            nonlocal size
            size = count

        def progress(done, total, filename, step):
            if filename and hasattr(feedback, "pause"):
                while feedback.pause.is_set() and not feedback.isCanceled():
                    import time

                    feedback.waiting.set()
                    time.sleep(0.05)
                feedback.waiting.clear()
            feedback.setProgress(min(99, 100 * done / total))
            if filename:
                prefix = ""
                if size:
                    prefix = f"{done // size + 1}/{total // size} datasets · {done % size + 1}/{size} steps | "
                    if hasattr(feedback, "pause"):
                        feedback.position = (done, total, size)
                feedback.setProgressText(
                    f"{prefix}{done}/{total} — {total - done} remaining | متبقي — {filename} — {step}"
                )

        try:
            results = run_batch(
                path,
                output,
                files=files,
                folder=folder,
                continue_on_error=keep_going,
                cancelled=feedback.isCanceled,
                progress=progress,
                started=started,
                recovery=getattr(feedback, "recovery", None),
                observer=feedback.events.emit
                if hasattr(feedback, "events")
                else lambda entry: None,
                **options,
            )
        except (ValueError, OSError, RuntimeError) as exc:
            reason = (
                str(exc)
                if isinstance(exc, (ValueError, RuntimeError))
                else type(exc).__name__
            )
            if isinstance(exc, UnicodeError):
                reason = "Invalid UTF-8"
            message = label("Cannot run", "تعذر التشغيل") + " — " + reason
            feedback.setProgressText(message)
            raise QgsProcessingException(message) from exc
        if hasattr(feedback, "outcome"):
            feedback.outcome = results
        stats = results["summary"]
        feedback.pushInfo(
            label(
                "Files completed, failed, skipped, cancelled",
                "ملفات مكتملة وفاشلة ومتخطاة وملغاة",
            )
            + " = "
            + ", ".join(
                str(stats[k]) for k in ("success", "failed", "skipped", "cancelled")
            )
        )
        if any(stats[k] for k in ("failed", "cancelled", "skipped")):
            raise QgsProcessingException(
                label(
                    "Incomplete. Check "
                    + results.get("report", "workflow-report.json"),
                    "التشغيل غير مكتمل. راجع "
                    + results.get("report", "workflow-report.json"),
                )
            )
        feedback.setProgress(100)
        return {
            "OUTPUT": str(output),
            "REPORT": str(output / results.get("report", "workflow-report.json")),
        }
