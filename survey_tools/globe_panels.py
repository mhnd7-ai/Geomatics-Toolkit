"""Secondary atlas controls. All dataset work is dispatched to the existing Job."""

from qgis.PyQt import sip
from qgis.PyQt.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QComboBox,
    QLineEdit,
    QTreeWidget,
    QTreeWidgetItem,
    QDialogButtonBox,
    QPlainTextEdit,
    QLabel,
)
from qgis.PyQt.QtCore import Qt
from .globe_rules import OPS, predicate
from .globe_map import button
from .globe import fold
from .geo_store import GeoError


def report(d, title, text):
    w = QDialog(d)
    w.setWindowTitle(title)
    w.resize(660, 420)
    box = QVBoxLayout(w)
    edit = QPlainTextEdit()
    edit.setReadOnly(True)
    edit.setPlainText(text)
    box.addWidget(edit)
    box.addWidget(button(d.t("Close", "إغلاق"), w.accept))
    w.exec_()
    if not sip.isdeleted(w):
        w.deleteLater()


def designer(d):
    t = d.t
    w = QDialog(d)
    w.setWindowTitle(t("Local conditions", "شروط التصفية المحلية"))
    v = QVBoxLayout(w)
    w.resize(630, 390)
    tree = QTreeWidget()
    tree.setColumnWidth(0, 210)
    tree.setColumnWidth(1, 125)
    tree.setHeaderLabels(
        t(["Field or group", "Operator", "Value"], ["حقل أو مجموعة", "مقارنة", "قيمة"])
    )
    v.addWidget(tree)
    line = QHBoxLayout()
    v.addLayout(line)
    field = QLineEdit()
    field.setPlaceholderText(t("Attribute", "اسم الحقل"))
    op = QComboBox()
    op.addItems(
        t(
            list(OPS),
            [
                "=",
                "!=",
                "يحتوي",
                "يبدأ",
                "ينتهي",
                "ضمن",
                "فارغ",
                "غائب",
                ">",
                ">=",
                "<",
                "<=",
                "قبل",
                "بعد",
            ],
        )
    )
    value = QLineEdit()
    value.setPlaceholderText(t("a|b or YYYY-MM-DD", "أ|ب أو YYYY-MM-DD"))
    for widget in (field, op, value):
        line.addWidget(widget)

    def insert(parent, node):
        group = node[0] in ("AND", "OR") and isinstance(node[1], list)
        item = QTreeWidgetItem(parent, [node[0]] if group else node)
        item.setData(0, Qt.UserRole, group)
        if group:
            for child in node[1:]:
                insert(item, child)
            item.setExpanded(True)
        return item

    root = (
        insert(tree, d.conditions) if d.conditions else QTreeWidgetItem(tree, ["AND"])
    )
    root.setData(0, Qt.UserRole, True)

    def add(group=None):
        p = tree.currentItem() or root
        if not p.data(0, Qt.UserRole):
            p = p.parent()
        if group:
            item = QTreeWidgetItem(p, [group])
            item.setData(0, Qt.UserRole, True)
            tree.setCurrentItem(item)
        elif field.text().strip() and field.text() not in ("AND", "OR"):
            insert(p, [field.text(), OPS[op.currentIndex()], value.text()])
        p.setExpanded(True)

    def remove():
        item = tree.currentItem()
        if item and item.parent():
            item.parent().removeChild(item)
        else:
            root.takeChildren()

    def read(item):
        if item.data(0, Qt.UserRole):
            return [item.text(0)] + [
                read(item.child(i)) for i in range(item.childCount())
            ]
        return [item.text(i) for i in range(3)]

    line = QHBoxLayout()
    v.addLayout(line)
    for text, fn in [
        (t("Add", "إضافة"), add),
        ("+ AND", lambda: add("AND")),
        ("+ OR", lambda: add("OR")),
        (t("Delete", "حذف"), remove),
        (t("Clear", "مسح"), root.takeChildren),
    ]:
        line.addWidget(button(text, fn))
    msg = QLabel(
        t(
            "Select a group before adding. Use | for alternatives.",
            "حدد المجموعة قبل الإضافة. افصل البدائل بعلامة |",
        )
    )
    v.addWidget(msg)
    buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    v.addWidget(buttons)

    def save():
        tree_value = read(root) if root.childCount() else []
        try:
            if tree_value:
                predicate(tree_value)
        except ValueError as exc:
            msg.setText(str(exc))
            return
        d.conditions = tree_value
        w.accept()

    buttons.accepted.connect(save)
    buttons.rejected.connect(w.reject)
    w.exec_()
    w.deleteLater()


def compare(a, b, check):
    from .globe_data import geom, area_share

    if not a or not b or len({(r["iso"], r["level"]) for r in a + b}) != 1:
        raise GeoError("Choose two editions of the same territory and level")

    def header(rows):
        r = rows[0]
        from .globe_prepare import envelope

        return f"{r.get('published') or '—'} · {r['iso']} ADM{r['level']} · {r['provider']} {r['version']} · {len(rows)} · {envelope(rows)} · invalid/غير صالح {sum(int(q['invalid']) for q in rows)} · parent/أصل {sum(bool(q.get('parent')) for q in rows)}"

    lines = [header(a), header(b), "Candidates only / مرشحين فقط · share A / B"]
    from qgis.core import QgsSpatialIndex, QgsFeature

    idx = QgsSpatialIndex()
    for i, r in enumerate(b):
        check()
        f = QgsFeature(i)
        f.setGeometry(geom(r))
        idx.addFeature(f)
    seen = set()
    for r in a:
        check()
        g = geom(r)
        found = []
        if not r["invalid"]:
            for i in idx.intersects(g.boundingBox()):
                check()
                s = b[i]
                if s["invalid"]:
                    continue
                h = geom(s)
                if not g.intersects(h) or g.touches(h):
                    continue
                x, y = area_share(g, h), area_share(h, g)
                seen.add(i)
                changed = " ≠" if fold(r["name"]) != fold(s["name"]) else ""
                found.append((x, f"{s['name']} {s['id']}{changed} {x:.4%}/{y:.4%}"))
        lines.append(
            f"{r['name']} {r['id']} → "
            + (" | ".join(z for _, z in sorted(found, reverse=True)) or "—")
        )
    lines.extend(
        "+? " + r["name"] + " " + r["id"] for i, r in enumerate(b) if i not in seen
    )
    return "\n".join(lines)


def remember(d):
    d.baseline = d.entries.copy()
    d.message(
        d.t("Stored comparison set", "تم حفظ مرجع المقارنة") + f" · {len(d.baseline)}"
    )


def difference(d):
    a, b = getattr(d, "baseline", []), d.entries.copy()
    title = d.t("Edition comparison", "مقارنة الإصدارات")
    d.submit(
        title,
        lambda check, p: compare(a, b, check),
        d.deferred(lambda text: report(d, title, text)),
    )


def search(d):
    from .globe import rank

    records = list(d.catalog.values())
    query = d.filter.text()

    def work(check, p):
        words = []
        for r in records:
            check()
            words.append(
                [
                    fold(w)
                    for w in (*r["aliases"], r["iso"], r["id"], r.get("parent") or "")
                ]
            )
        return [records[i] for i in rank(query, words, True)]

    def done(results):
        d.filter.blockSignals(True)
        d.filter.clear()
        d.filter.blockSignals(False)
        d.received(results)
        d.message(
            d.t("Loaded index only", "الفهرس المحمل فقط")
            + f" · {len(results)}/{len(records)}"
        )

    d.submit(d.t("Search loaded levels", "بحث في المستويات المحملة"), work, done)
