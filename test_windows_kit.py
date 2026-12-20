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
