"""Build matching RTL PDF, Markdown and blank acceptance forms."""

import csv
from pathlib import Path
from qgis.PyQt.QtGui import QFont, QColor, QImage
from qgis.PyQt.QtCore import Qt, QRectF
from survey_tools.pages import pdf, paint, text, INK, ACCENT, PAPER

HERE = Path(__file__).resolve().parent
TITLE = "QGIS_Phase3D_Manual_Testing_AR"
SHORT = "I1 I2 C2 V2 A X1 P1 R1 B"
INTRO = [
    "الخطة السريعة • حوالي ٢٠–٣٠ دقيقة لو البرنامج جاهز. نفّذ بالترتيب",
    SHORT,
    "الخطة الموسعة • نفّذ باقي البنود. الوقت تقديري. مش مطلوب تعرض ملفاتك الحقيقية أو توقف البرنامج بالقوة.",
    "طريقة التشغيل الموحدة لكل ملف JSON",
    "من Plugins افتح Survey Tools ثم Automation. اضغط Clear batch ثم Open JSON. افتح المجلد اللي بيبدأ بالرقم المذكور واختار الملف. سيب كل الطبقات والحقول زي ما هي. اختار No checkpoints إلا في اختبارات الاستعادة.",
    "اضغط Output folder. اعمل مجلد فاضي خارج الحزمة باسم رقم البند ثم Select Folder. اضغط Run saved workflow. استنى النتيجة وافتح المجلد من File Explorer. في البند التالي استخدم مجلد جديد. ملفات القوالب بتقرأ البيانات اللي جنبها.",
    "بعد كل اختبار استخدم Win + Shift + S واحفظ الصورة في 15 باسم رقم البند وامتداد png. اكتب النتيجة في نسخة من جدول 14. اكتب PASS عند التطابق وFAIL عند الاختلاف وNOT TESTED لو ما نفذتش.",
    "لو حصل خطأ راجع View ثم Panels ثم Log Messages. راجع صلاحية المجلد والمسار وبروفايل الاختبار والملفات اللي جنب القالب. صوّر الرسالة بعد إخفاء المسارات الشخصية. ما تكتبش فوق المدخلات.",
]


def paragraph(p, y, s, color=INK, size=39):
    font = QFont("DejaVu Sans")
    font.setPixelSize(size)
    p.setFont(font)
    p.setPen(QColor(color))
    p.setLayoutDirection(Qt.RightToLeft)
    flags = int(Qt.AlignRight | Qt.AlignTop | Qt.TextWordWrap)
    rect = QRectF(120, y, 1860, 2600)
    h = p.boundingRect(rect, flags, s).height()
    p.drawText(rect, flags, s)
    return y + h + 30


def generate(dirs):
    chapters = []
    md = ["# دليل اختبار QGIS 3.44.16 على ويندوز", *INTRO]
    rows = []
    for line in (HERE / "cases.txt").read_text(encoding="utf8").splitlines():
        if line.startswith("# "):
            chapters.append((line[2:], []))
            md.append("#" + line)
        else:
            item = line.split("|")
            code, ar, en, file, how, expected, ref = item
            chapters[-1][1].append(item)
            md.extend(
                [f"### {code} · {ar} — {en}", file, how, expected, f"`{code}.png`"]
            )
            rows.append(
                [
                    code,
                    ar + " / " + en,
                    file,
                    expected + " / " + ref,
                    "",
                    "",
                    code + ".png",
                    "",
                ]
            )
    (dirs[13] / (TITLE + ".md")).write_text("\n\n".join(md) + "\n", encoding="utf8")
    with (dirs[14] / "Checklist.csv").open("w", encoding="utf-8-sig", newline="") as f:
        csv.writer(f, lineterminator="\n").writerows(
            [
                [
                    "ID",
                    "Feature / الأداة",
                    "Input / الملف",
                    "Expected / المتوقع",
                    "Actual / الفعلي",
                    "Pass or Fail / النتيجة",
                    "Screenshot / الصورة",
                    "Notes / ملاحظات",
                ],
                *rows,
            ]
        )
    pages = [("اختبار اللابتوب", []), *chapters, ("شاشات فعلية • لينكس", [])]
    with pdf(dirs[13] / (TITLE + ".pdf"), 150) as (writer, painter):
        for n, (title, items) in enumerate(pages, 1):

            def draw(p):
                p.fillRect(0, 0, 2100, 290, QColor(INK))
                text(
                    p,
                    100,
                    20,
                    1900,
                    80,
                    "SURVEY TOOLS    /    1.8.0   EXPERIMENTAL      •      QGIS   3.44.16",
                    38,
                    "#7fe3ce",
                    True,
                )
                text(p, 100, 110, 1900, 130, title, 65, "white", True, True)
                y = 365
                if n == 1:
                    for s in INTRO:
                        y = paragraph(p, y, s, ACCENT if s == SHORT else INK, 46) + 35
                elif n == len(pages):
                    for key, caption in [
                        (
                            "builder-ar",
                            "١ • زر تشغيل سير العمل الكامل في الأعلى، والمراقب في الأسفل.",
                        ),
                        (
                            "wizard",
                            "٢ • اختار القالب الأول، ثم ملف البيانات ومجلد النتائج.",
                        ),
                    ]:
                        pic = QImage(
                            str(
                                HERE.parents[1]
                                / "docs/qa/phase3d/desktop"
                                / (key + ".png")
                            )
                        )
                        if pic.isNull():
                            raise ValueError("Missing real screenshot")
                        small = pic.scaled(
                            1770, 1010, Qt.KeepAspectRatio, Qt.SmoothTransformation
                        )
                        p.drawImage((2100 - small.width()) // 2, int(y), small)
                        y = paragraph(p, y + 1040, caption, ACCENT) + 55
                for code, ar, en, file, how, expected, ref in items:
                    p.fillRect(95, int(y), 1910, 95, QColor(PAPER))
                    text(p, 120, y, 1100, 95, code + "    " + file, 36, ACCENT, True)
                    text(p, 1220, y, 750, 95, ar, 44, INK, True, True)
                    y = paragraph(p, y + 118, how)
                    y = paragraph(p, y, expected, ACCENT) + 45
                if y > 2820:
                    raise ValueError((title, y))
                text(
                    p,
                    105,
                    2820,
                    1900,
                    90,
                    f"{n}  /  {len(pages)}     •     WINDOWS     /     QA     •     "
                    + "رقم البند هو اسم الصورة",
                    35,
                    ACCENT,
                    True,
                )

            if n > 1 and not writer.newPage():
                raise OSError("Guide pagination")
            paint(painter, draw, 2100, 2970)
    with pdf(dirs[14] / "Checklist.pdf", 150) as (writer, painter):
        for start in range(0, len(rows), 5):

            def form(p):
                text(
                    p,
                    100,
                    60,
                    1900,
                    100,
                    "SURVEY TOOLS   •   1.8.0     /     سجل الاختبار",
                    55,
                    INK,
                    True,
                )
                for i, row in enumerate(rows[start : start + 5]):
                    y = 230 + i * 525
                    p.fillRect(100, y, 1900, 80, QColor(PAPER))
                    text(
                        p,
                        120,
                        y,
                        1860,
                        80,
                        "   •   ".join(row[:3] + [row[6]]),
                        32,
                        ACCENT,
                        True,
                    )
                    h = paragraph(p, y + 98, row[3], INK, 32)
                    if h > y + 345:
                        raise ValueError("Checklist overflow")
                    text(
                        p,
                        120,
                        y + 348,
                        1850,
                        60,
                        "Actual / الفعلي   ________________________________    Pass or Fail / النتيجة   ________",
                        34,
                    )
                    text(
                        p,
                        120,
                        y + 420,
                        1850,
                        60,
                        "Notes / ملاحظات   ___________________________________________________________",
                        34,
                    )

            if start and not writer.newPage():
                raise OSError("Checklist pagination")
            paint(painter, form, 2100, 2970)
