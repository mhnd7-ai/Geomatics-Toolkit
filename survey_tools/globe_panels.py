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


def discover(d):
    from .globe_prepare import discover_fields

    opts = dict(source=d.source_key(), categories=d.chosen(), input=d.local.text(),
                region=d.region.text(), member=d.member.text(), accept=d.terms.isChecked(),
                geometry=d.geometry.currentIndex(), atlas=d.atlas.isChecked())
    cache = d.cache()

    def work(check, progress):
        try:
            return discover_fields(cache, opts, check, progress)
        except (ValueError, OSError, RuntimeError):
            check()
            return {}

    d.submit(d.t("Inspect fields", "فحص الحقول"), work,
             d.deferred(lambda schema: designer(d, schema)))


def designer(d, schema=None):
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
    choices = QComboBox()
    choices.setEditable(True)
    for name, kind in sorted((schema or {}).items()):
        choices.addItem(name, kind)
    choices.setCurrentIndex(-1)
    field = choices.lineEdit()
    hint = QLabel(t("Local or cached fields · manual entry available",
                    "حقول محلية أو محفوظة · يمكن الكتابة يدويًا") if schema else
                  t("Schema unavailable · enter field manually", "الحقول غير متاحة · اكتب اسم الحقل"))
    v.addWidget(hint)
    if schema:
        choices.currentTextChanged.connect(lambda name: hint.setText(schema.get(name, "…")))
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
    for widget in (choices, op, value):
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


def compare(a, b, check, minimum=95, tolerance=1):
    from .globe_data import geom
    from .globe_review import meter, metrics, split_seam

    if not (0 <= minimum <= 100 and 0 <= tolerance <= 1e9):
        raise GeoError("Invalid comparison thresholds")
    for side in (a, b):
        if len({(r["provider"], r["version"]) for r in side}) > 1:
            raise GeoError("Mixed editions")
        if len({r["id"] for r in side}) != len(side):
            raise GeoError("Duplicate identifiers")

    if not a or not b or len({(r["iso"], r["level"]) for r in a + b}) != 1:
        raise GeoError("Choose two editions of the same territory and level")

    def header(rows):
        r = rows[0]
        from .globe_prepare import envelope

        return f"{r.get('published') or '—'} · {r['iso']} ADM{r['level']} · {r['provider']} {r['version']} · {len(rows)} · {envelope(rows)} · invalid/غير صالح {sum(int(q['invalid']) for q in rows)} · parent/أصل {sum(bool(q.get('parent')) for q in rows)}"

    lines = [header(a), header(b), "Candidates only / مرشحين فقط · share A / B",
             f"Min A & B ≥ {minimum}% · |Δ| ≤ {tolerance} km² · WGS84"]
    from qgis.core import QgsSpatialIndex, QgsFeature

    d = meter()
    idx = QgsSpatialIndex()
    shapes = {}
    for i, r in enumerate(b):
        check()
        if r["invalid"]:
            continue
        shapes[i] = split_seam(geom(r))
        f = QgsFeature(i)
        f.setGeometry(shapes[i])
        idx.addFeature(f)
    matches = []
    counts = {}
    for r in a:
        check()
        found = []
        matches.append(found)
        if r["invalid"]:
            continue
        g = split_seam(geom(r))
        for i in idx.intersects(g.boundingBox()):
            check()
            h = shapes[i]
            if not g.intersects(h) or g.touches(h):
                continue
            values = metrics(d, g, h, minimum, tolerance)
            if values:
                found.append((values, i))
                counts[i] = counts.get(i, 0) + 1
    for r, found in zip(a, matches):
        check()
        labels = []
        for (left, right, x, y, delta, within), i in sorted(
            found, key=lambda pair: (-pair[0][2], pair[1])
        ):
            s = b[i]
            tag = "within / ضمن الحدود" if within else "review / راجع"
            if len(found) > 1 or counts[i] > 1:
                tag += " · ambiguous / متعدد"
            elif (within and r["provider"] == s["provider"] and r["id"] == s["id"]
                  and fold(r["name"]) != fold(s["name"])):
                tag += " · possible rename / تغيير اسم محتمل"
            changed = " ≠" if fold(r["name"]) != fold(s["name"]) else ""
            labels.append(
                f"{s['name']} {s['id']}{changed} {x:.4%}/{y:.4%} · "
                f"A {left:.6f} B {right:.6f} |Δ| {delta:.6f} km² · {tag}"
            )
        missing = "invalid / غير صالح" if r["invalid"] else "—"
        lines.append(f"{r['name']} {r['id']} → " + (" | ".join(labels) or missing))
    lines.extend(
        ("invalid / غير صالح " if r["invalid"] else "+? ") + r["name"] + " " + r["id"]
        for i, r in enumerate(b) if i not in counts
    )
    return "\n".join(lines)


def review_parent(d):
    from qgis.PyQt.QtWidgets import QInputDialog
    from .globe import key
    from .globe_review import decision, apply_review

    selected = d.highlights()
    if d.job or not d.parents or len(selected) != 1:
        d.message(d.t("Select one child under a parent", "اختار منطقة واحدة بعد التفرع"))
        return
    child, parent = selected[0], d.parents[-1]
    if child.get("_parent_key") != key(parent):
        d.message(d.t("Reload this parent first", "أعد تحميل المنطقة الأصل أولاً"))
        return
    records = d.settings("parent_reviews", {})
    token = str(key(child))
    old = child.get("parent_review", {})
    title = d.t("Local review", "مراجعة محلية")
    actions = d.t(["Approve locally", "Reject link", "Reset to source"],
                  ["اعتماد محلي", "رفض العلاقة", "رجوع للمصدر"])
    choice, ok = QInputDialog.getItem(
        d, title, d.title(child) + " → " + d.title(parent)
        + "\n" + str(child.get("relation")) + " · " + old.get("evidence", ""),
        actions, 0, False,
    )
    if not ok:
        return
    if choice == actions[2]:
        if not old:
            return
        records.pop(token, None)
    else:
        note, ok = QInputDialog.getText(
            d, title, d.t("Reference or reason (saved with export)",
                          "المرجع أو السبب (يُحفظ مع التصدير)"), text=old.get("evidence", "")
        )
        if not ok:
            return
        try:
            item = decision(child, parent, "accept" if choice == actions[0] else "reject", note)
        except GeoError as exc:
            d.message(str(exc))
            return
        if token in records and not old and not d.confirm(d.t(
            "Replace another local parent decision?", "استبدال قرار تبعية محلي سابق؟"
        )):
            return
        records[token] = item
    d.put("parent_reviews", records)
    updated = apply_review(child, parent, records)
    d.set_entries([updated if key(r) == key(child) else r for r in d.entries])
    # Remove any stale basket copy, including copies reachable through Undo.
    d.set_rows([r for r in d.rows if key(r) != key(child)], False)
    d.history = [[r for r in group if key(r) != key(child)] for group in d.history]
    d.highlight([updated])
    d.message(d.t("Review saved. Re-add the child if needed.",
                  "تم الحفظ. أعد إضافة المنطقة عند الحاجة."))


def remember(d):
    d.baseline = d.entries.copy()
    d.message(
        d.t("Stored comparison set", "تم حفظ مرجع المقارنة") + f" · {len(d.baseline)}"
    )


def difference(d):
    a, b = getattr(d, "baseline", []), d.entries.copy()
    minimum, delta = d.compare_share.value(), d.compare_delta.value()
    title = d.t("Edition comparison", "مقارنة الإصدارات")
    d.submit(
        title,
        lambda check, p: compare(a, b, check, minimum, delta),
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


def country_report(d):
    selected = d.country.currentData()
    lines = [d.t("Catalog coverage, not live availability. Compare editions before use.",
                 "تغطية الكتالوج فقط. راجع الإصدارات قبل الاستخدام.")]
    for iso, data in sorted(d.countries.items()):
        if selected and selected != iso:
            continue
        lines.append(f"\n{iso} · {data['name']}")
        lines.append("Natural Earth ADM0 · " + ("✓" if data.get("ne") else "—"))
        if data.get("cached_levels"):
            lines.append(d.t("Cached files", "ملفات محفوظة") + " · " + ", ".join(data["cached_levels"]))
        if not data.get("levels"):
            lines.append("geoBoundaries · —")
        for level, item in sorted(data.get("levels", {}).items()):
            lines.append(f"{level} · {item['id']} · {item.get('year') or '—'} · "
                         f"{item.get('count') or '—'}")
        lines.extend("⚠ " + x for x in data.get("issues", []))
        lines.extend(data.get("changes", []))
    report(d, d.t("Coverage and ID changes", "التغطية وتغييرات الأكواد"), "\n".join(lines))


def clear_search(d):
    from .globe_index import clear

    if d.confirm(d.t("Clear search index? Downloaded files will be kept.",
                     "مسح فهرس البحث؟ ملفات الحدود هتفضل محفوظة.")):
        cache = d.cache()
        d.submit(d.t("Clear index", "مسح الفهرس"), lambda check, p: clear(cache, check),
                 lambda _: d.catalog.clear())


def cached_search(d):
    from qgis.PyQt.QtWidgets import QInputDialog
    from .globe_index import search as find, resolve

    cache, query = d.cache(), d.filter.text()
    title = d.t("Cached boundaries", "الحدود المحفوظة")

    def show(entries):
        r = entries[0]
        d.parents = []
        d.search.clear()
        d.continent.setCurrentIndex(0)
        d.subregion.setCurrentIndex(0)
        d.scope.setCurrentIndex(0)
        d.country_list()
        d.country.setCurrentIndex(max(0, d.country.findData(r["iso"])))
        d.provider.setCurrentIndex(("gb", "ne", "hdx").index(r["provider"]))
        d.changed()
        d.level.setCurrentIndex(d.level.findData(int(r["level"])))
        d.filter.clear()
        d.timer.stop()
        d.received(entries)
        d.highlight(entries)
        d.crumb.setText(title + " · " + d.title(entries[0]))

    def choose(hits):
        if not hits:
            d.message(d.t("No indexed match. Cache a catalog and its boundaries first.",
                          "مفيش تطابق. احفظ الكتالوج والحدود الأول."))
            return
        labels = [
            f"{n}. {name} · {iso} ADM{level} · {provider} · {ident}"
            for n, (provider, iso, level, ident, name, _) in enumerate(hits[:100], 1)
        ]
        prompt = d.t("First 100. Refine your query.", "أول ١٠٠ نتيجة. حدّد بحثك.") if len(hits) > 100 else title
        value, ok = QInputDialog.getItem(d, title, prompt, labels, 0, False)
        if ok and not d.closed:
            hit = hits[labels.index(value)]
            d.submit(title, lambda check, p: resolve(cache, hit, check, p), show)

    d.submit(title, lambda check, p: find(cache, query, check, p), d.deferred(choose))


def height_tool(d):
    from qgis.PyQt.QtWidgets import QInputDialog
    from .geo_reference import egm96_height

    title = d.t("Point height (m)", "ارتفاع نقطة بالمتر")
    choices = ["WGS 84 → EGM96", "EGM96 → WGS 84"]
    mode, ok = QInputDialog.getItem(d, title, title, choices, 0, False)
    if not ok:
        return
    values = []
    for label, limit in [(d.t("Longitude", "خط الطول"), 180),
                         (d.t("Latitude", "خط العرض"), 90),
                         (title, 100000)]:
        value, ok = QInputDialog.getDouble(d, title, label, 0, -limit, limit, 8)
        if not ok:
            return
        values.append(value)
    try:
        z, grids = egm96_height(*values, reverse=mode == choices[1])
    except (ValueError, RuntimeError) as exc:
        report(d, title, str(exc))
        return
    report(d, title, f"{mode}\n{z:.4f} m\n" + ", ".join(grids))
