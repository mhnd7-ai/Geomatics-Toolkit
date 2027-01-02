"""Boundary between the enhanced recognizer and the hospital evidence writer."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from survey_tools.hospital_extract import extract_file
from survey_tools.ocr_engine import (
    BoundingBox,
    OCREngine,
    Table,
    TableCell,
    create_extraction_candidate,
    validate_hospital_statistics,
)


def sample(year):
    return create_extraction_candidate(
        Table([]),
        TableCell(3, 2, "١٧", "١٧", bbox=BoundingBox(10, 20, 30, 40), confidence=0.55),
        "Test",
        "Hospitals",
        {
            "area": "Test",
            "indicator": "Hospitals",
            "page": 2,
            "table_id": 4,
            "year": year,
            "ocr_engine": "tesseract-psm6",
        },
    )


class Pipeline(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "scan.pdf"
        self.path.write_bytes(b"%PDF-1.4")
        legacy = patch(
            "survey_tools.hospital_extract.pdf",
            side_effect=AssertionError("legacy fallback"),
        )
        legacy.start()
        self.addCleanup(legacy.stop)

    def read(self, **kwargs):
        return list(
            extract_file(self.path, iso3="EGY", source="QA", ocr="enhanced", **kwargs)
        )

    def test_structured_only(self):
        with patch.object(
            OCREngine,
            "extract_candidates",
            return_value=validate_hospital_statistics([sample(2024)]),
        ) as run:
            (row,) = self.read(year="٢٠٢٤")
            run.assert_called_once()
            self.assertEqual(run.call_args.args[1]["year"], 2024)
            self.assertEqual(
                (row["page"], row["table"], row["row"], row["column"]), (2, 4, 3, 2)
            )
            self.assertEqual(
                (row["value"], row["year"], row["year_basis"]), (17, 2024, "provided")
            )
            self.assertEqual(row["method"], "ocr-tesseract-psm6")
            self.assertEqual(row["review"], "required")
            self.assertIn("OCR needs independent review", row["warnings"])
            self.assertTrue(row["ocr"]["validation"]["low_confidence"])
            self.assertEqual(row["ocr"]["bbox"]["page"], 2)

    def test_years(self):
        for year, expected in [
            (None, None),
            ("", None),
            (" ", None),
            (2024, 2024),
            ("2024", 2024),
        ]:
            with self.subTest(year=year):
                (candidate,) = validate_hospital_statistics([sample(year)])
                self.assertEqual(candidate.observation_year, expected)

    def test_reject_before_recognition(self):
        with patch.object(OCREngine, "extract_candidates") as run:
            for year in ("xx", "2023/24", True, 2024.1, 9999):
                with (
                    self.subTest(year=year),
                    self.assertRaisesRegex(ValueError, "year"),
                ):
                    self.read(year=year)
            run.assert_not_called()

    def test_no_native_substitution(self):
        with (
            patch.object(OCREngine, "extract_candidates", return_value=[]),
            self.assertRaisesRegex(ValueError, "Enhanced OCR"),
        ):
            self.read()
        for exc in (RuntimeError("backend"), InterruptedError("stop")):
            with (
                patch.object(OCREngine, "extract_candidates", side_effect=exc),
                self.assertRaisesRegex(type(exc), str(exc)),
            ):
                self.read()

    def test_single_recognition_per_unique_page_and_diagnostics(self):
        from survey_tools import ocr_engine as ocr
        from survey_tools.hospital_inputs import pdf

        with (
            patch.object(ocr.subprocess, "run") as info,
            patch.object(ocr, "render_pdf_page") as render,
            patch.object(ocr, "assess_image_quality", return_value={}),
            patch.object(ocr, "preprocess_image"),
            patch.object(
                ocr, "run_tesseract", side_effect=ValueError("missing language")
            ) as recognize,
        ):
            info.return_value.stdout = "Pages: 2"
            with self.assertRaisesRegex(ValueError, "page 2: missing language"):
                self.read(pages=[2, 2])
            self.assertEqual(info.call_count, 1)
            self.assertEqual(render.call_count, 2)
            self.assertEqual(
                [(c.kwargs["dpi"], c.kwargs["psm"]) for c in recognize.call_args_list],
                [(300, 6), (300, 4), (400, 6), (400, 4)],
            )
            with self.assertRaisesRegex(ValueError, "valid PDF pages"):
                self.read(pages=[3])
            with self.assertRaisesRegex(ValueError, "languages"):
                self.read(language="eng --help")
            recognize.side_effect = InterruptedError("cancelled")
            with self.assertRaisesRegex(InterruptedError, "cancelled"):
                self.read()

        with (
            patch.object(OCREngine, "process_pdf", return_value=[]) as process,
            patch(
                "survey_tools.hospital_inputs.run_tool",
                side_effect=AssertionError("legacy tool"),
            ),
        ):
            self.assertEqual(
                list(pdf(self.path, lambda: None, [1], "enhanced", "eng")), []
            )
            process.assert_called_once()
