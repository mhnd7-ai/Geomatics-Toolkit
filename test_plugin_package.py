import ast
import tempfile
import unittest
from configparser import ConfigParser
from pathlib import Path, PurePosixPath
from zipfile import ZipFile

from scripts.build_plugin import PLUGIN, build


def _normalize_text(content, name):
    """Normalize line endings for text files to handle cross-platform zip differences."""
    if name.endswith((".py", ".json", ".txt", ".md", ".cfg", ".ini")):
        return content.replace(b"\r\n", b"\n")
    return content


class PackageTests(unittest.TestCase):
    def test_download_matches_sources(self):
        with tempfile.TemporaryDirectory() as directory:
            built = build(Path(directory))
            with ZipFile(PLUGIN.parent / "dist" / built.name) as actual, ZipFile(built) as expected:
                self.assertEqual(sorted(actual.namelist()), sorted(expected.namelist()))
                for name in expected.namelist():
                    actual_content = _normalize_text(actual.read(name), name)
                    expected_content = _normalize_text(expected.read(name), name)
                    self.assertEqual(actual_content, expected_content, name)

    def test_installable_and_reproducible(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            first = build(root / "first")
            second = build(root / "second")
            self.assertEqual(first.read_bytes(), second.read_bytes())
            with ZipFile(first) as package:
                expected = {f"survey_tools/{p.name}" for p in PLUGIN.iterdir() if p.is_file()}
                config_dir = PLUGIN / "config"
                if config_dir.exists():
                    expected.update(f"survey_tools/config/{p.name}" for p in config_dir.iterdir() if p.is_file())
                self.assertEqual(set(package.namelist()), expected | {"survey_tools/", "survey_tools/config/"})
                self.assertTrue(package.getinfo("survey_tools/").is_dir())
                self.assertTrue(package.getinfo("survey_tools/config/").is_dir())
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
                allowed_names = {"metadata.txt", "icon.png", "LICENSE", "classifications.json", "national_records.json"}
                allowed_dirs = {"config/"}
                for name in names:
                    if name == "survey_tools/":
                        continue
                    path = PurePosixPath(name)
                    self.assertEqual(path.parts[0], "survey_tools")
                    self.assertFalse(any(p.startswith(".") for p in path.parts))
                    self.assertNotIn("\\", name)
                    if len(path.parts) == 3:
                        self.assertEqual(path.parts[1], "config")
                        self.assertIn(path.name, allowed_names)
                    else:
                        self.assertEqual(len(path.parts), 2)
                        self.assertTrue(path.suffix == ".py" or path.name in allowed_names or name.endswith("/") and name in [f"survey_tools/{d}" for d in allowed_dirs])
                    if path.suffix == ".py":
                        ast.parse(package.read(name).decode("utf-8"), filename=name)
                for required in ("__init__.py", "metadata.txt", "LICENSE", "icon.png"):
                    self.assertIn(f"survey_tools/{required}", names)
                self.assertIn("survey_tools/config/classifications.json", names)
                self.assertIn("survey_tools/config/national_records.json", names)
                metadata = ConfigParser()
                metadata.read_string(package.read("survey_tools/metadata.txt").decode("utf-8"))
                general = metadata["general"]
                for key in ("name", "qgisMinimumVersion", "version", "description", "about", "author", "email", "homepage", "repository", "tracker"):
                    self.assertTrue(general.get(key, "").strip(), key)
                for key in ("homepage", "repository", "tracker"):
                    self.assertTrue(general[key].startswith("https://"), key)
                self.assertEqual(archive.name, f"survey_tools-{general['version']}.zip")
