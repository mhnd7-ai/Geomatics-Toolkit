"""Offline integrity tests for the Windows laptop kit, including Windows CI."""

import csv
import hashlib
import io
import json
from pathlib import Path, PureWindowsPath
import unittest
from zipfile import ZipFile

from survey_tools.templates import TEMPLATES

DIST = Path(__file__).resolve().parent / "dist"


class WindowsKit(unittest.TestCase):
    def test_distribution(self):
        with ZipFile(DIST / "Geomatics-Windows-QA-1.7.1.zip") as kit:
            self.assertIsNone(kit.testzip())
            names = kit.namelist()
            self.assertEqual(len(set(map(str.casefold, names))), len(names))
            manifest = {}
            for line in kit.read("SHA256SUMS.txt").decode().splitlines():
                digest, name = line.split("  ", 1)
                self.assertFalse(PureWindowsPath(name).anchor)
                self.assertNotIn("..", PureWindowsPath(name).parts)
                self.assertEqual(
                    hashlib.sha256(kit.read(name)).hexdigest(), digest, name
                )
                manifest[name] = digest
            self.assertEqual(set(names), set(manifest) | {"SHA256SUMS.txt"})
            plugin = "survey_tools-1.7.1.zip"
            self.assertEqual(kit.read("Plugin/" + plugin), (DIST / plugin).read_bytes())
            for i, doc in enumerate(TEMPLATES, 1):
                self.assertEqual(json.loads(kit.read(f"Lab/{i:02}.json")), doc)
            with ZipFile(io.BytesIO(kit.read("Lab/SurveyLab.qgz"))) as project:
                xml = project.read("SurveyLab.qgs")
                self.assertNotIn(b"/tmp/", xml)
                self.assertEqual(xml.count(b"<datasource>./"), 7)
                self.assertIn(b"LabLayout", xml)
            items = list(
                csv.DictReader(
                    io.StringIO(kit.read("Checklist.csv").decode("utf-8-sig"))
                )
            )
            self.assertEqual(len(items), 49)
            self.assertEqual(len({r["ID"] for r in items}), 49)
            for row in items:
                self.assertIn(row["ID"] + ".png", kit.read("Guide-AR.md").decode())
            self.assertTrue(kit.read("Guide-AR.pdf").startswith(b"%PDF"))
            self.assertEqual(sum(n.endswith("/report.pdf") for n in names), 9)

    def test_phase3d(self):
        from survey_tools.presets import preset

        with ZipFile(DIST / "Geomatics-QGIS-Phase3D-Testing-Kit.zip") as kit:
            self.assertIsNone(kit.testzip())
            names = kit.namelist()
            self.assertEqual(len(set(n.casefold() for n in names)), len(names))
            self.assertEqual(len({n.split("/")[0] for n in names if "/" in n}), 15)
            manifest = set()
            for line in kit.read("SHA256SUMS.txt").decode().splitlines():
                h, p = line.split("  ", 1)
                manifest.add(p)
                self.assertFalse(PureWindowsPath(p).anchor)
                self.assertNotIn("..", PureWindowsPath(p).parts)
                self.assertEqual(hashlib.sha256(kit.read(p)).hexdigest(), h)
            self.assertEqual(manifest | {"SHA256SUMS.txt"}, set(names))
            self.assertEqual(
                kit.read("01-Plugin/survey_tools-1.8.0.zip"),
                (DIST / "survey_tools-1.8.0.zip").read_bytes(),
            )
            for k in "ABCD":
                self.assertEqual(
                    json.loads(kit.read(f"05-Full-Workflow-Presets/{k}.json")),
                    preset(k),
                )
            for n in names:
                if n.endswith(".xlsx"):
                    with ZipFile(io.BytesIO(kit.read(n))) as z:
                        self.assertIsNone(z.testzip())
                if n.endswith(".pdf"):
                    self.assertIn(b"%%EOF", kit.read(n)[-50:])

    def test_final_181(self):
        with ZipFile(DIST / "Geomatics-QGIS-v1.8.1-Final-Testing-Kit.zip") as kit:
            names=kit.namelist()
            self.assertIsNone(kit.testzip())
            self.assertEqual(len(names),len(set(n.casefold() for n in names)))
            self.assertEqual(len({n.split("/")[0] for n in names if "/" in n}),13)
            inventory=set()
            for line in kit.read("SHA256SUMS.txt").decode().splitlines():
                checksum,path=line.split("  ",1)
                self.assertFalse(PureWindowsPath(path).anchor)
                self.assertNotIn("..",PureWindowsPath(path).parts)
                self.assertEqual(hashlib.sha256(kit.read(path)).hexdigest(),checksum)
                inventory.add(path)
            self.assertEqual(inventory|{"SHA256SUMS.txt"},set(names))
            self.assertEqual(kit.read("01-Installable-Plugin/survey_tools-1.8.1.zip"),(DIST/"survey_tools-1.8.1.zip").read_bytes())
            for path in names:
                if path.endswith(".xlsx"):
                    with ZipFile(io.BytesIO(kit.read(path))) as book:
                        self.assertIsNone(book.testzip())
                if path.endswith(".pdf"):
                    self.assertIn(b"%%EOF",kit.read(path)[-50:])
