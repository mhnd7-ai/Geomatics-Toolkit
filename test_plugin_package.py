import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from scripts.build_plugin import PLUGIN, build


class PackageTests(unittest.TestCase):
    def test_installable_and_reproducible(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            first = build(root / "first")
            second = build(root / "second")
            self.assertEqual(first.read_bytes(), second.read_bytes())
            with ZipFile(first) as package:
                expected = {f"survey_tools/{p.name}" for p in PLUGIN.iterdir() if p.is_file()}
                self.assertEqual(set(package.namelist()), expected)
                for name in expected:
                    self.assertEqual(package.read(name), (PLUGIN.parent / name).read_bytes())
