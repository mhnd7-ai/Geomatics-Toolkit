"""Stage local document observations separately from reviewed statistics."""

import csv
import json
from pathlib import Path
from typing import ClassVar

from qgis.core import (
    QgsProcessingAlgorithm,
    QgsProcessingException,
    QgsProcessingParameterEnum,
    QgsProcessingParameterFile,
    QgsProcessingParameterFolderDestination,
    QgsProcessingParameterString,
)

from .facility_ai import Centroids
from .hospital_extract import extract_file, reference_year
from .hospital_resolution import review_passes
from .pages import collection
from .service_workflow import check_cancelled, label


class HospitalExtract(QgsProcessingAlgorithm):
    def name(self):
        return "hospital_extract"

    def displayName(self):
        return label(
            "Extract hospital evidence for review", "استخراج بيانات المستشفيات للمراجعة"
        )

    def groupId(self):
        return "globalatlas"

    def group(self):
        return label("Global atlas data", "بيانات الأطلس العالمي")

    def createInstance(self):
        return HospitalExtract()

    def shortHelpString(self):
        return label(
            "Local only. adaptive retries table regions and caches review evidence. intelligent uses discovery first. ai_pixels uses optional local models, local_pixels uses Tesseract. All three detect languages. discover searches all pages when PAGES is empty. geometry uses existing PDF text, vision uses pixels only. smart checks native rows first, cached forces OCR. Both save local page evidence. Set LANG to auto or specify packs. Review source columns, scope and totals before use. No official statistics are changed.",
            "ملفات محلية فقط. adaptive يعيد قراءة الجداول ويحفظ القراءات للمراجعة. intelligent يفحص النص أولًا، وai_pixels يستخدم النماذج المحلية الاختيارية وlocal_pixels يستخدم Tesseract مع اكتشاف اللغة. discover يكتشف الصفحات تلقائيا. geometry للنص الموجود وvision للصور فقط. smart يفحص النص أولا وcached يفرض القراءة الضوئية. كلاهما يحفظ أدلة محلية. استخدم auto للغات. راجع الأعمدة والنطاق والمجاميع لكل قراءة ضوئية منفصلة. لا يتم تغيير الإحصاءات الرسمية.",
        )

    choices: ClassVar = {
        "KIND": (
            "auto",
            "pdf",
            "xlsx",
            "xls",
            "csv",
            "html",
            "json",
            "xml",
            "sdmx",
            "geojson",
            "arcgis",
            "ckan",
            "rest",
            "wfs",
            "gpkg",
            "shp",
        ),
        "OCR": ("auto", "never", "always", "enhanced", "smart", "cached", "discover", "geometry", "vision", "intelligent", "ai_pixels", "local_pixels","adaptive"),
        "CALENDAR": ("gregorian", "buddhist", "hijri", "solar_hijri"),
        "DECIMAL": (".", ","),
    }

    def initAlgorithm(self, config=None):
        self.addParameter(
            QgsProcessingParameterFile(
                "INPUT", label("Local document or ZIP", "ملف محلي أو أرشيف")
            )
        )
        for name, en, ar, default, optional in [
            ("ISO3", "Country ISO3", "رمز الدولة", None, False),
            ("SOURCE", "Public citation", "مرجع المصدر", None, False),
            ("YEAR", "Reference year if absent", "سنة الرصد عند غيابها", None, True),
            ("PAGES", "PDF pages e.g. 2,5", "أرقام الصفحات مثل 2,5", None, True),
            (
                "COLUMN",
                "Reviewed PDF numeric field / row width, e.g. 4/4",
                "ترتيب العمود الرقمي وعدد الأعمدة مثل 4/4",
                None,
                True,
            ),
            ("LANG", "OCR languages", "لغات القراءة الضوئية", "eng", False),
        ]:
            self.addParameter(
                QgsProcessingParameterString(
                    name, label(en, ar), defaultValue=default, optional=optional
                )
            )
        for key, desc in zip(
            self.choices,
            [
                "Format | الصيغة",
                "OCR | القراءة الضوئية",
                "Calendar | التقويم",
                "Decimal | العلامة العشرية",
            ],
        ):
            self.addParameter(
                QgsProcessingParameterEnum(
                    key, desc, options=list(self.choices[key]), defaultValue=0
                )
            )
        self.addParameter(
            QgsProcessingParameterFile(
                "TRAINING",
                label("Reviewed name,category CSV", "ملف تدريب مراجع للاسم والتصنيف"),
                optional=True,
            )
        )
        self.addParameter(
            QgsProcessingParameterFolderDestination(
                "OUTPUT", label("New review directory", "مجلد مراجعة جديد")
            )
        )

    def processAlgorithm(self, parameters, context, feedback):
        def check():
            check_cancelled(feedback)

        def field(k):
            return self.parameterAsString(parameters, k, context).strip()

        def choice(k):
            return self.choices[k][self.parameterAsEnum(parameters, k, context)]

        dest = Path(field("OUTPUT"))
        try:
            check()
            model = None
            if field("TRAINING"):
                with Path(field("TRAINING")).open(
                    encoding="utf-8-sig", newline=""
                ) as f:
                    model = Centroids(csv.DictReader(f), check)
            column, width = (
                map(int, field("COLUMN").split("/"))
                if field("COLUMN")
                else (None, None)
            )
            if column is not None and column < 1:
                raise ValueError("Use one-based field numbers")
            cache_dir = None
            if choice("OCR") in ("smart", "cached","adaptive"):
                from .geo_store import default_root

                cache_dir = default_root().parent / "hospital-ocr-v1"
            records = extract_file(
                field("INPUT"),
                cache_dir=cache_dir,
                diagnostic=lambda item: feedback.pushInfo(json.dumps(item)),
                iso3=field("ISO3").upper(),
                source=field("SOURCE"),
                year=reference_year(field("YEAR")),
                pages=[int(x) for x in field("PAGES").split(",")]
                if field("PAGES")
                else None,
                column=column - 1 if column else None,
                width=width,
                language=field("LANG"),
                kind=None if choice("KIND") == "auto" else choice("KIND"),
                ocr=choice("OCR"),
                calendar=choice("CALENDAR"),
                decimal=choice("DECIMAL"),
                check=check,
                model=model,
            )
            count = 0
            ocr_rows = []
            with collection(dest, check) as stage:
                with (stage / "review.jsonl").open("x", encoding="utf8") as out:
                    for count, record in enumerate(records, 1):
                        print(
                            json.dumps(record, ensure_ascii=False, allow_nan=False),
                            file=out,
                        )
                        if record["method"].startswith("ocr"):
                            if len(ocr_rows) >= 50000:
                                raise ValueError(
                                    "Split OCR review into smaller page sets"
                                )
                            ocr_rows.append(record)
                        if count % 1000 == 0:
                            feedback.setProgressText(str(count))
                if ocr_rows:
                    with (stage / "comparison.jsonl").open("x", encoding="utf8") as out:
                        for item in review_passes(ocr_rows):
                            check()
                            print(json.dumps(item, ensure_ascii=False), file=out)
                if not count:
                    raise ValueError(
                        label(
                            "No hospital fields identified. Check headers, format and OCR.",
                            "لم يتم تحديد أعمدة مستشفيات. راجع العناوين والصيغة والقراءة الضوئية.",
                        )
                    )
            feedback.pushInfo(
                label(
                    f"{count} candidates. Review required.",
                    f"{count} قراءة تحتاج مراجعة.",
                )
            )
            return {"OUTPUT": str(dest)}
        except (
            ValueError,
            OSError,
            TypeError,
            KeyError,
            RuntimeError,
            csv.Error,
        ) as exc:
            raise QgsProcessingException(str(exc)) from exc


class HospitalReview(QgsProcessingAlgorithm):
    """Review normalized local registry and observation inputs without transmission."""

    def name(self):
        return "hospital_review"

    def displayName(self):
        return label(
            "Review hospital identities and spatial evidence",
            "مراجعة تكرار المستشفيات والأدلة المكانية",
        )

    def groupId(self):
        return "globalatlas"

    def group(self):
        return label("Global atlas data", "بيانات الأطلس العالمي")

    def createInstance(self):
        return HospitalReview()

    def shortHelpString(self):
        return label(
            "Local JSON with sites, observations and counts. Sites need a unique uid, iso3, provider and optional WGS84 lon/lat. Only confirmed, issuer-scoped site IDs collapse.",
            "ملف محلي للسجلات والأدلة والأعداد. يلزم معرّف فريد وكود الدولة والمصدر. الدمج يتطلب معرّف موقع موثق من نفس الجهة.",
        )

    def initAlgorithm(self, config=None):
        self.addParameter(
            QgsProcessingParameterFile(
                "INPUT", label("Local review JSON", "ملف المراجعة المحلي")
            )
        )
        self.addParameter(
            QgsProcessingParameterFolderDestination(
                "OUTPUT", label("New review directory", "مجلد مراجعة جديد")
            )
        )

    def processAlgorithm(self, parameters, context, feedback):
        from .hospital_inputs import fingerprint
        from .hospital_resolution import context as spatial
        from .hospital_resolution import counts, resolve
        from .hospital_tables import unique

        def check():
            check_cancelled(feedback)

        path = Path(self.parameterAsString(parameters, "INPUT", context))
        dest = Path(self.parameterAsString(parameters, "OUTPUT", context))
        try:
            check()
            sha = fingerprint(path, check)
            data = json.loads(path.read_bytes(), object_pairs_hook=unique)
            if (
                not isinstance(data, dict)
                or not data
                or set(data) - {"sites", "observations", "counts"}
                or not any(data.values())
            ):
                raise ValueError("Use sites, observations or counts")
            if any(
                not isinstance(group, list)
                or len(group) > 100000
                or not all(isinstance(x, dict) for x in group)
                for group in data.values()
            ):
                raise ValueError("Split into lists of up to 100000 records")
            sites = data.get("sites", [])
            out = resolve(sites, check)
            out["input_sha256"] = sha
            out["levels"] = counts(data.get("counts", []))
            out["review"] = "required"
            if fingerprint(path, check) != sha:
                raise ValueError("Input changed")
            with collection(dest, check) as stage:
                with (stage / "review.json").open("x", encoding="utf8") as f:
                    json.dump(out, f, ensure_ascii=False, allow_nan=False)
                if data.get("observations"):
                    with (stage / "spatial.jsonl").open("x", encoding="utf8") as f:
                        for row in spatial(sites, data["observations"], check):
                            print(
                                json.dumps(row, ensure_ascii=False, allow_nan=False),
                                file=f,
                            )
            return {"OUTPUT": str(dest)}
        except (
            ValueError,
            OSError,
            KeyError,
            TypeError,
            OverflowError,
            AttributeError,
        ) as exc:
            raise QgsProcessingException(
                label(
                    "Check local input and destination",
                    "راجع الملف المحلي ومجلد الإخراج",
                )
            ) from exc

class HospitalDashboard(HospitalReview):
    def name(self):return "hospital_dashboard"
    def displayName(self):return label("Hospital data dashboard and refresh","لوحة بيانات المستشفيات والتحديث")
    def createInstance(self):return HospitalDashboard()
    def shortHelpString(self):
        return label("Select hospital_matrix.json in the reviewed Hospital C matrix folder. Open index.html in the new report. Country restricts checks only. Map points are country labels.","اختر ملف hospital_matrix.json من مجلد مصفوفة المرحلة C وافتح index.html من التقرير الجديد. اختيار الدولة يحدد نطاق الفحص فقط. نقاط العرض تمثل الدول.")
    def initAlgorithm(self,config=None):
        self.addParameter(QgsProcessingParameterFile("INPUT",label("Hospital C matrix JSON","مصفوفة المستشفيات")))
        self.addParameter(QgsProcessingParameterFile("STATE",label("Private state directory","مجلد حالة التحديث"),behavior=QgsProcessingParameterFile.Folder))
        self.addParameter(QgsProcessingParameterString("ISO3",label("Country (blank = all)","كود الدولة أو اتركه فارغاً للكل"),optional=True))
        self.addParameter(QgsProcessingParameterEnum("MODE",label("Mode","الوضع"),options=["Offline report | تقرير محلي","Refresh online | تحديث عبر الإنترنت","Due online | التحديثات المستحقة"],defaultValue=0))
        self.addParameter(QgsProcessingParameterFolderDestination("OUTPUT",label("New report folder","مجلد التقرير الجديد")))
    def processAlgorithm(self,parameters,context,feedback):
        import sqlite3
        from .hospital_dashboard import snapshot,export
        from .hospital_engine import refresh
        def check():check_cancelled(feedback)
        def field(k):return self.parameterAsString(parameters,k,context).strip()
        mode=self.parameterAsEnum(parameters,"MODE",context)
        root=Path(field("STATE"))
        folder=Path(field("INPUT")).parent
        def progress(k,i,n):
            feedback.setProgress(90*i/n)
            feedback.setProgressText(k)
        try:
            if mode:
                refresh(root,folder,country=field("ISO3").upper(),offline=False,due=mode==2,resume=True,check=check,progress=progress)
            data=snapshot(root,folder)
            export(data,field("OUTPUT"),check,True)
            feedback.setProgress(100)
            return {"OUTPUT":field("OUTPUT")}
        except (OSError,ValueError,RuntimeError,sqlite3.Error) as exc:
            raise QgsProcessingException(str(exc)) from exc
