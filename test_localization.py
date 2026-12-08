"""Static checks that keep the Arabic and English interface text consistent.

The plugin imports QGIS, so these tests read the source with ``ast`` instead of importing it.
They cannot judge translation quality; they catch missing, swapped, mixed-digit or
terminology-inconsistent strings, and documentation that names a tool differently from the menu.
"""
import ast
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SOURCES = sorted((ROOT / "survey_tools").glob("*.py"))
ARABIC = re.compile(r"[؀-ۿ]")
ARABIC_INDIC_DIGITS = re.compile(r"[٠-٩۰-۹]")
LETTERS = re.compile(r"[A-Za-z]{3,}")


def string_pairs(path):
    """Yield (line, english, arabic) for tr(...)/self.t(...) calls and tuple pairs in plugin.py."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            name = node.func.id if isinstance(node.func, ast.Name) else getattr(node.func, "attr", "")
            args = node.args
            if name in ("tr", "t") and len(args) == 2 and all(
                    isinstance(a, ast.Constant) and isinstance(a.value, str) for a in args):
                yield node.lineno, args[0].value, args[1].value
        elif isinstance(node, ast.Tuple) and len(node.elts) == 2 and all(
                isinstance(e, ast.Constant) and isinstance(e.value, str) for e in node.elts):
            en, ar = node.elts[0].value, node.elts[1].value
            if ARABIC.search(ar) and not ARABIC.search(en):
                yield node.lineno, en, ar


def all_pairs():
    found = []
    for path in SOURCES:
        for line, en, ar in string_pairs(path):
            found.append((f"{path.name}:{line}", en, ar))
    return found


class InterfaceTextTests(unittest.TestCase):
    def test_every_string_has_both_languages(self):
        pairs = all_pairs()
        self.assertGreater(len(pairs), 40)
        problems = []
        for where, en, ar in pairs:
            if not en.strip() or not ar.strip():
                problems.append(f"{where}: empty text")
            if ARABIC.search(en):
                problems.append(f"{where}: Arabic letters in the English text")
            if not ARABIC.search(ar):
                problems.append(f"{where}: Arabic text has no Arabic letters: {ar!r}")
            if ARABIC_INDIC_DIGITS.search(ar):
                problems.append(f"{where}: Arabic-Indic digits; the interface uses Western digits")
        self.assertEqual(problems, [])

    def test_sentence_punctuation_agrees(self):
        problems = []
        for where, en, ar in all_pairs():
            if len(en) > 25 and en.rstrip().endswith(".") != ar.rstrip().endswith("."):
                problems.append(f"{where}: final full stop differs: {en!r} / {ar!r}")
        self.assertEqual(problems, [])

    def test_terminology_is_consistent(self):
        rules = [
            (r"\bCRS\b", ("إحداثيات",), "CRS"),
            (r"\bgeometr(y|ies)\b", ("هندس",), "geometry"),
            (r"\blayers?\b", ("طبق",), "layer"),
            (r"\bDEMs?\b|\belevation", ("ارتفاع", "منسوب"), "elevation / DEM"),
            (r"\bpoints?\b|\bcontrol", ("نقط", "نقاط", "ضبط", "النقطة"), "point"),
            (r"\bpolygon", ("مضلع",), "polygon"),
        ]
        problems = []
        for where, en, ar in all_pairs():
            for pattern, stems, label in rules:
                if re.search(pattern, en, re.I) and not any(stem in ar for stem in stems):
                    problems.append(f"{where}: {label!r} in English but none of {stems} in {ar!r}")
        self.assertEqual(problems, [])

    def test_menu_has_nine_tools_and_hints_match(self):
        tree = ast.parse((ROOT / "survey_tools/plugin.py").read_text(encoding="utf-8"))
        lists = {}
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name) \
                    and node.targets[0].id in ("actions", "hints") and isinstance(node.value, ast.List):
                lists[node.targets[0].id] = [tuple(e.value for e in item.elts) for item in node.value.elts]
        self.assertEqual(len(lists["actions"]), 9)
        self.assertEqual(len(lists["hints"]), len(lists["actions"]))
        self.assertEqual(len({en for en, _ in lists["actions"]}), 9)
        self.assertEqual(len({ar for _, ar in lists["actions"]}), 9)

    def test_documentation_uses_the_menu_names(self):
        tree = ast.parse((ROOT / "survey_tools/plugin.py").read_text(encoding="utf-8"))
        menu = next([tuple(e.value for e in item.elts) for item in node.value.elts]
                    for node in ast.walk(tree)
                    if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "actions")
        manual = (ROOT / "docs/qa/QGIS-Manual-Testing.md").read_text(encoding="utf-8")
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        for english, arabic in menu:
            with self.subTest(tool=english):
                self.assertIn(arabic, manual)
                self.assertIn(english, manual)
                self.assertIn(english, readme)


if __name__ == "__main__":
    unittest.main()
