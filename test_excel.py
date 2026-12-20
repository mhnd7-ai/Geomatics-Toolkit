import tempfile
from pathlib import Path
import unittest
from zipfile import ZipFile
from xml.etree import ElementTree as ET
from survey_tools.excel import workbook, cell, col


class Spreadsheet(unittest.TestCase):
    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "نتائج.xlsx"
            with workbook(path, ["id", "Z", "note"], {"unit": "m"}, True, 3) as append:
                for i in range(3):
                    append(["001", None if i else -3.125, "=1+1 & مدرسة"])
            with ZipFile(path) as z:
                self.assertIsNone(z.testzip())
                for key in z.namelist():
                    ET.fromstring(z.read(key))
                self.assertIn("xl/worksheets/sheet3.xml", z.namelist())
                self.assertNotIn(b"<f>", z.read("xl/worksheets/sheet2.xml"))
            with self.assertRaises(FileExistsError):
                with workbook(path, ["a"]):
                    pass
        self.assertEqual(col(16384), "XFD")
        for bad in (float("nan"), "x" * 32768, "\0"):
            with self.assertRaises(ValueError):
                cell(bad)
