"""Controlled failures with synthetic page candidates. No PDF tools required."""

import subprocess
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from survey_tools import ocr_automation as a
from survey_tools.hospital_extract import extract_file
from survey_tools.ocr_windows import crop
from test_ocr_pipeline import sample


def noop(*args, **kw):
    pass


class Recovery(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.pdf = self.root / "test.pdf"
        self.pdf.write_bytes(b"%PDF-test")
        self.events = []
        self.env = {
            "packs": {"eng": None},
            "tools": {"tesseract": True, "pdftoppm": True},
        }
        self.calls = []

        def collect(path, context, pages):
            c = sample(context["year"])
            c.iso3 = context["iso3"]
            c.document_sha256 = context["sha256"]
            c.page_number = pages[0]
            c.administrative_area = str(c.page_number)
            self.calls.extend(pages)
            return [c], []

        for mock in (
            patch.object(a.engine, "pdf_length", return_value=2),
            patch.object(a, "environment", return_value=self.env),
            patch.object(a.engine.OCREngine, "collect", side_effect=collect),
        ):
            self.collect = mock.start()
            self.addCleanup(mock.stop)

    def extract(self, **options):
        return list(
            extract_file(
                self.pdf,
                source="fixture",
                iso3="EGY",
                ocr="cached",
                cache_dir=self.root,
                diagnostic=self.events.append,
                **options,
            )
        )

    def test_interrupted_resume_and_corruption(self):
        def cancel():
            if self.calls == [1] and list(self.root.glob("*/review.json")):
                raise InterruptedError("cancel")

        with self.assertRaises(InterruptedError):
            self.extract(check=cancel)
        file = next(self.root.glob("*/review.json"))
        (file.parent / "writing.tmp").write_bytes(b"partial")
        with patch("socket.socket.connect", side_effect=AssertionError):
            self.assertEqual(len(self.extract()), 2)
        self.assertEqual(self.calls, [1, 2])
        file.write_bytes(b"broken")
        self.assertEqual([r["review"] for r in self.extract()], ["required"] * 2)
        self.assertIn("corrupt", [e["event"] for e in self.events])
        self.assertEqual(self.calls, [1, 2, 1])
        self.assertFalse(list(self.root.glob("*/writing.tmp")))

    def test_concurrent_single_writer(self):
        with ThreadPoolExecutor(3) as pool:
            results = list(pool.map(lambda _: self.extract(pages=[1, 1]), range(3)))
        self.assertEqual([r[0]["value"] for r in results], [17] * 3)
        self.assertEqual(self.calls, [1])

    def test_identity(self):
        for year in [2020, 2020, 2021]:
            self.extract(pages=[1], year=year)
        self.pdf.write_bytes(b"%PDF-different")
        self.extract(pages=[1], year=2021)
        self.env["version"] = "new"
        self.extract(pages=[1], year=2021)
        self.assertEqual(len(self.calls), 4)

    def test_missing_or_invalid(self):
        with self.assertRaisesRegex(ValueError, "language packs"):
            self.extract(language="fra")
        self.env["tools"]["tesseract"] = None
        with self.assertRaisesRegex(ValueError, "dependency"):
            self.extract()
        with self.assertRaisesRegex(ValueError, "pages"):
            self.extract(pages=[0])
        with self.assertRaisesRegex(ValueError, "field"):
            self.extract(column=2, width=1)
        self.pdf.write_bytes(b"corrupt")
        with self.assertRaisesRegex(ValueError, "signature"):
            self.extract()

    def test_timeout_success_and_exhaustion(self):
        original = self.collect.side_effect

        def timeout(*args):
            if self.collect.call_count <= 2:
                raise subprocess.TimeoutExpired("tesseract", 120)
            return original(*args)

        with patch.object(a.time, "sleep") as sleep:
            self.collect.side_effect = timeout
            self.assertEqual(len(self.extract(pages=[1])), 1)
            self.assertEqual(self.collect.call_count, 3)
            self.assertEqual(sleep.call_count, 9)
            self.collect.side_effect = subprocess.TimeoutExpired("tesseract", 120)
            with self.assertRaisesRegex(ValueError, "processing failure"):
                self.extract(pages=[2])
            self.assertEqual(self.collect.call_count, 6)
            self.assertEqual(self.extract(pages=[1])[0]["value"], 17)
            self.assertEqual(self.collect.call_count, 6)

    def test_source_change_never_commits(self):
        def change():
            self.pdf.write_bytes(b"%PDF-replaced")
            return self.env

        with (
            patch.object(a, "environment", side_effect=change),
            self.assertRaisesRegex(ValueError, "changed"),
        ):
            self.extract()
        self.assertFalse(list(self.root.glob("*/review.json")))

    def test_offline_scripts_and_geometry(self):
        for text, expected in [
            ("المستشفيات والمراكز", "ara"),
            ("Nombre des hôpitaux", "fra"),
            ("Número de hospitais", "por"),
        ]:
            self.assertEqual(
                a.choose("auto", text, {expected: None}, self.pdf, 1, noop), expected
            )
        with self.assertRaisesRegex(ValueError, "Invalid window"):
            crop(self.pdf, 1, [200, 0, 100, 500], (500, 500), None)

    def test_empty_layout_not_committed(self):
        self.collect.side_effect = None
        self.collect.return_value = ([], ["1"])
        with self.assertRaisesRegex(ValueError, "no hospital candidates"):
            self.extract(pages=[1])
        self.assertFalse(list(self.root.glob("*/review.json")))


class PageRotation(unittest.TestCase):
    def test_display_coordinates(self):
        from survey_tools.ocr_windows import dimensions

        with patch("subprocess.run") as run:
            for angle in (0, 90, 180, 270, -90, 45):
                run.return_value.stdout = f"Page 1 rot: {angle}\nMediaBox: -10 10 790 510"
                if angle == 45:
                    with self.assertRaises(ValueError):
                        dimensions(Path("test.pdf"), 1)
                else:
                    self.assertEqual(
                        dimensions(Path("test.pdf"), 1),
                        (500, 800) if angle % 180 else (800, 500),
                    )
