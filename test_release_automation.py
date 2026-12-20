"""Test release staging without a GitHub token or any release publication."""

from configparser import ConfigParser
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
from unittest import TestCase
from unittest.mock import patch

from autocad.build_marketplace import tooltips
from scripts import prepare_release as release


class ReleaseTests(TestCase):
    def setUp(self):
        metadata = ConfigParser()
        metadata.read(release.PLUGIN / "metadata.txt", encoding="utf-8")
        self.tag = "v" + metadata["general"]["version"]

    def test_prepare_and_verify_checksums(self):
        with TemporaryDirectory() as folder:
            output = Path(folder) / "assets"
            assets = release.prepare(output, self.tag)
            self.assertEqual(
                {p.name for p in assets},
                {f"survey_tools-{self.tag[1:]}.zip", release.OUTPUT.name},
            )
            expected = {
                f"{sha256(p.read_bytes()).hexdigest()}  {p.name}" for p in assets
            }
            self.assertEqual(set((output / "SHA256SUMS.txt").read_text().splitlines()), expected)
            notes = (output / "RELEASE_NOTES.md").read_text()
            self.assertIn(self.tag, notes)
            self.assertIn("unsigned AutoCAD review bundle", notes)
            self.assertTrue(all(p.is_file() for p in assets))
            self.assertEqual((output / release.OUTPUT.name).read_bytes(), release.OUTPUT.read_bytes())

    def test_rejects_mismatched_and_malformed_tags(self):
        with TemporaryDirectory() as folder:
            output = Path(folder) / "assets"
            for tag in ("v0.0.0", self.tag[1:], self.tag + "-rc1", "../" + self.tag):
                with self.subTest(tag=tag), self.assertRaisesRegex(ValueError, "must match"):
                    release.prepare(output, tag)
            self.assertFalse(output.exists())

    def test_rejects_nonempty_destination_without_overwriting(self):
        with TemporaryDirectory() as folder:
            output = Path(folder)
            existing = output / "keep.txt"
            existing.write_text("keep")
            with self.assertRaisesRegex(ValueError, "new or empty"):
                release.prepare(output, self.tag)
            self.assertEqual(existing.read_text(), "keep")

    def test_rejects_different_autocad_payload(self):
        with TemporaryDirectory() as folder, patch.object(release, "build_cad", return_value=b"wrong"):
            with self.assertRaisesRegex(ValueError, "AutoCAD review ZIP does not match"):
                release.prepare(Path(folder) / "assets", self.tag)
            self.assertFalse((Path(folder) / "assets" / "SHA256SUMS.txt").exists())

    def test_builder_rejects_dtd_and_entity_declarations(self):
        for xml in (b'<!DOCTYPE x><x/>', b'<!DOCTYPE x [<!ENTITY a "unsafe">]><x>&a;</x>'):
            with self.subTest(xml=xml), self.assertRaisesRegex(ValueError, "DTD"):
                tooltips(xml)

    def test_rejects_different_qgis_payload(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "dist").mkdir()
            tracked = root / "dist" / f"survey_tools-{self.tag[1:]}.zip"
            with ZipFile(tracked, "w") as archive:
                archive.writestr("unrelated.txt", b"wrong")
            with patch.object(release, "ROOT", root):
                with self.assertRaisesRegex(ValueError, "QGIS ZIP does not match"):
                    release.prepare(root / "assets", self.tag)
            self.assertFalse((root / "assets" / "SHA256SUMS.txt").exists())

    def test_accepts_equivalent_zip_with_different_container_metadata(self):
        def repack(data):
            result = BytesIO()
            with ZipFile(BytesIO(data)) as original, ZipFile(result, "w") as changed:
                for name in reversed(original.namelist()):
                    content = original.read(name)
                    changed.writestr(name, repack(content) if name.endswith(".cuix") else content)
            return result.getvalue()

        tracked = release.OUTPUT.read_bytes()
        alternative = repack(tracked)
        self.assertNotEqual(alternative, tracked)
        with TemporaryDirectory() as folder, patch.object(release, "build_cad", return_value=alternative):
            output = Path(folder) / "assets"
            release.prepare(output, self.tag)
            self.assertEqual((output / release.OUTPUT.name).read_bytes(), tracked)
