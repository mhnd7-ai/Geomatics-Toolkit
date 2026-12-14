import ast
import tempfile
import unittest
from configparser import ConfigParser
from pathlib import Path, PurePosixPath
from zipfile import ZipFile

from scripts.build_plugin import PLUGIN, build


class PackageTests(unittest.TestCase):
    def test_download_matches_sources(self):
        with tempfile.TemporaryDirectory() as directory:
            built = build(Path(directory))
            with ZipFile(PLUGIN.parent / "dist" / built.name) as actual, ZipFile(built) as expected:
                self.assertEqual(sorted(actual.namelist()), sorted(expected.namelist()))
                for name in expected.namelist():
                    self.assertEqual(actual.read(name), expected.read(name), name)

    def test_installable_and_reproducible(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            first = build(root / "first")
            second = build(root / "second")
            self.assertEqual(first.read_bytes(), second.read_bytes())
            with ZipFile(first) as package:
                expected = {f"survey_tools/{p.name}" for p in PLUGIN.iterdir() if p.is_file()}
                self.assertEqual(set(package.namelist()), expected | {"survey_tools/"})
                self.assertTrue(package.getinfo("survey_tools/").is_dir())
                for name in expected:
                    self.assertEqual(package.read(name), (PLUGIN.parent / name).read_bytes())

    def test_publication_package(self):
        with tempfile.TemporaryDirectory() as directory:
            archive = build(Path(directory))
            self.assertLessEqual(archive.stat().st_size, 25_000_000)
            with ZipFile(archive) as package:
                self.assertIsNone(package.testzip())
                names = package.namelist()
                self.assertEqual(len(names), len(set(names)))
                self.assertTrue(package.getinfo("survey_tools/").is_dir())
                for name in names:
                    if name == "survey_tools/":
                        continue
                    path = PurePosixPath(name)
                    self.assertEqual(len(path.parts), 2)
                    self.assertEqual(path.parts[0], "survey_tools")
                    self.assertFalse(any(p.startswith(".") for p in path.parts))
                    self.assertNotIn("\\", name)
                    self.assertTrue(path.suffix == ".py" or path.name in {"metadata.txt", "icon.png", "LICENSE"})
                    if path.suffix == ".py":
                        ast.parse(package.read(name).decode("utf-8"), filename=name)
                for required in ("__init__.py", "metadata.txt", "LICENSE", "icon.png"):
                    self.assertIn(f"survey_tools/{required}", names)
                metadata = ConfigParser()
                metadata.read_string(package.read("survey_tools/metadata.txt").decode("utf-8"))
                general = metadata["general"]
                for key in ("name", "qgisMinimumVersion", "version", "description", "about", "author", "email", "homepage", "repository", "tracker"):
                    self.assertTrue(general.get(key, "").strip(), key)
                for key in ("homepage", "repository", "tracker"):
                    self.assertTrue(general[key].startswith("https://"), key)
                self.assertEqual(archive.name, f"survey_tools-{general['version']}.zip")
