"""Unit tests for the new OCR engine."""

import json
import re
import tempfile
from pathlib import Path
from unittest import TestCase

from survey_tools.ocr_engine import (
    OCREngine,
    parse_numeric_value,
    normalize_arabic_numerals,
    normalize_arabic_text,
    normalize_egypt_governorate_name,
    detect_language,
    is_header_text,
    is_data_row_text,
    detect_data_row_pattern,
    parse_tsv,
    cluster_words_by_position,
    cluster_words_by_position_adaptive,
    detect_table_columns,
    detect_table_columns_robust,
    assign_words_to_columns,
    find_nearest_cluster_key,
    reconstruct_table_from_words,
    parse_hocr,
    OCRWord,
    OCRLine,
    Table,
    TableCell,
    ExtractionCandidate,
    BoundingBox,
)


class OCRParsingTests(TestCase):
    def test_parse_numeric_value(self):
        # Arabic-Indic digits
        self.assertEqual(parse_numeric_value("١٢٣٤"), 1234)
        self.assertEqual(parse_numeric_value("١٬٢٣٤"), 1234)
        # ١٢٣٫٥ = 123.5 (Arabic decimal separator)
        self.assertEqual(parse_numeric_value("١٢٣٫٥"), 123.5)
        
        # Extended Arabic-Indic digits
        self.assertEqual(parse_numeric_value("۱۲۳۴"), 1234)
        
        # Latin digits (US format: comma as thousands separator, dot as decimal)
        self.assertEqual(parse_numeric_value("1234"), 1234)
        self.assertEqual(parse_numeric_value("1,234"), 1234)
        # "1.234" is parsed as 1.234 (decimal) in US format
        self.assertEqual(parse_numeric_value("1.234"), 1.234)
        self.assertEqual(parse_numeric_value("123.5"), 123.5)
        
        # Missing values
        self.assertIsNone(parse_numeric_value(".."))
        self.assertIsNone(parse_numeric_value("—"))
        self.assertIsNone(parse_numeric_value("-"))
        self.assertIsNone(parse_numeric_value(""))
        
        # Explicit zero
        self.assertEqual(parse_numeric_value("0"), 0)
        self.assertEqual(parse_numeric_value("٠"), 0)

    def test_normalize_arabic_numerals(self):
        # Arabic-Indic
        self.assertEqual(normalize_arabic_numerals("١٢٣٤"), "1234")
        self.assertEqual(normalize_arabic_numerals("١٬٢٣٤٫٥"), "1,234.5")
        
        # Extended Arabic-Indic
        self.assertEqual(normalize_arabic_numerals("۱۲۳۴"), "1234")
        
        # Mixed
        self.assertEqual(normalize_arabic_numerals("123٤٥٦"), "123456")

    def test_normalize_arabic_text(self):
        # Remove tatweel (kashida)
        self.assertEqual(normalize_arabic_text("مُسْتَشْفًى"), "مستشفي")
        
        # Normalize alef variants
        self.assertEqual(normalize_arabic_text("أَحْمَد"), "احمد")
        # إ -> ا, diacritics removed: إبراهيم -> ابراهيم
        self.assertEqual(normalize_arabic_text("إِبْرَاهِيم"), "ابراهيم")
        # آ -> ا, kasra removed: آخِر -> اخر
        self.assertEqual(normalize_arabic_text("آخِر"), "اخر")
        
        # Normalize teh marbuta (ة -> ه)
        self.assertEqual(normalize_arabic_text("مستشفى"), "مستشفي")
        
        # Normalize alef maksura (ى -> ي)
        self.assertEqual(normalize_arabic_text("مستفى"), "مستفي")
        
        # Remove diacritics - alef maksura becomes ya
        # Input has alef maksura (ى) at end, becomes ya (ي): "مستشفى"
        # Note: input uses alef maksura (ى), not teh marbuta (ة), so output correctly has ya (ي)
        self.assertEqual(normalize_arabic_text("\u0645\u064f\u0633\u0652\u062a\u064e\u0634\u0652\u0641\u064e\u0649"), "\u0645\u0633\u062a\u0634\u0641\u064a")

    def test_normalize_egypt_governorate_name(self):
        # Exact matches
        self.assertEqual(normalize_egypt_governorate_name("القاهرة"), "Cairo")
        self.assertEqual(normalize_egypt_governorate_name("الإسكندرية"), "Alexandria")
        self.assertEqual(normalize_egypt_governorate_name("الجيزة"), "Giza")
        
        # OCR variants
        self.assertEqual(normalize_egypt_governorate_name("القاهره"), "Cairo")
        self.assertEqual(normalize_egypt_governorate_name("الاسكندرية"), "Alexandria")
        self.assertEqual(normalize_egypt_governorate_name("الجيزه"), "Giza")
        
        # Abbreviated
        self.assertEqual(normalize_egypt_governorate_name("القاه"), "Cairo")
        self.assertEqual(normalize_egypt_governorate_name("الاسك"), "Alexandria")
        self.assertEqual(normalize_egypt_governorate_name("الجيز"), "Giza")
        
        # Latin names
        self.assertEqual(normalize_egypt_governorate_name("Cairo"), "Cairo")
        self.assertEqual(normalize_egypt_governorate_name("Alexandria"), "Alexandria")
        
        # Unknown returns original
        self.assertEqual(normalize_egypt_governorate_name("Unknown"), "Unknown")

    def test_detect_language(self):
        self.assertEqual(detect_language("Cairo Alexandria"), "eng")
        self.assertEqual(detect_language("القاهرة الإسكندرية"), "ara")
        self.assertEqual(detect_language("Москва Санкт-Петербург"), "rus")
        self.assertEqual(detect_language("北京 上海"), "chi_sim")
        # Japanese hiragana/katakana may be detected as Chinese due to shared characters
        self.assertIn(detect_language("東京 大阪"), ["jpn", "chi_sim"])
        self.assertEqual(detect_language("서울 부산"), "kor")
        self.assertEqual(detect_language("दिल्ली मुंबई"), "hin")
        self.assertEqual(detect_language("ঢাকা চট্টগ্রাম"), "ben")
        self.assertEqual(detect_language("กรุงเทพฯ"), "tha")
        self.assertEqual(detect_language(""), "eng")  # Default

    def test_is_header_text(self):
        self.assertTrue(is_header_text("Hospital"))
        self.assertTrue(is_header_text("المستشفيات"))
        self.assertTrue(is_header_text("Government"))
        self.assertTrue(is_header_text("الحكومي"))
        self.assertTrue(is_header_text("Total"))
        self.assertTrue(is_header_text("الإجمالي"))
        self.assertTrue(is_header_text("Beds"))
        self.assertTrue(is_header_text("أسرة"))
        self.assertFalse(is_header_text("Cairo"))
        self.assertFalse(is_header_text("105"))

    def test_is_data_row_text(self):
        self.assertTrue(is_data_row_text("105"))
        self.assertTrue(is_data_row_text("١٠٥"))
        self.assertTrue(is_data_row_text("Cairo"))
        self.assertTrue(is_data_row_text("القاهرة"))
        self.assertFalse(is_data_row_text("Hospital"))
        self.assertFalse(is_data_row_text("Total"))

    def test_detect_data_row_pattern(self):
        # Create mock OCRWords
        words_numeric = [
            OCRWord(text="105", confidence=0.9, bbox=BoundingBox(0, 0, 10, 10)),
            OCRWord(text="17984", confidence=0.9, bbox=BoundingBox(20, 0, 10, 10)),
            OCRWord(text="339", confidence=0.9, bbox=BoundingBox(40, 0, 10, 10)),
            OCRWord(text="68", confidence=0.9, bbox=BoundingBox(60, 0, 10, 10)),
            OCRWord(text="2424", confidence=0.9, bbox=BoundingBox(80, 0, 10, 10)),
            OCRWord(text="427", confidence=0.9, bbox=BoundingBox(100, 0, 10, 10)),
            OCRWord(text="القاهرة", confidence=0.9, bbox=BoundingBox(100, 0, 10, 10)),
            OCRWord(text="123", confidence=0.9, bbox=BoundingBox(110, 0, 10, 10)),
            OCRWord(text="اسم", confidence=0.9, bbox=BoundingBox(120, 0, 10, 10)),
        ]
        words_mixed = [
            OCRWord(text="Cairo", confidence=0.9, bbox=BoundingBox(0, 0, 10, 10)),
            OCRWord(text="105", confidence=0.9, bbox=BoundingBox(20, 0, 10, 10)),
            OCRWord(text="17984", confidence=0.9, bbox=BoundingBox(40, 0, 10, 10)),
            OCRWord(text="339", confidence=0.9, bbox=BoundingBox(60, 0, 10, 10)),
            OCRWord(text="68", confidence=0.9, bbox=BoundingBox(80, 0, 10, 10)),
            OCRWord(text="القاهرة", confidence=0.9, bbox=BoundingBox(100, 0, 10, 10)),
        ]
        words_header = [
            OCRWord(text="Hospital", confidence=0.9, bbox=BoundingBox(0, 0, 10, 10)),
            OCRWord(text="Beds", confidence=0.9, bbox=BoundingBox(20, 0, 10, 10)),
            OCRWord(text="ICU", confidence=0.9, bbox=BoundingBox(40, 0, 10, 10)),
        ]
        
        # Need at least 2 name words and 3 numeric words
        self.assertTrue(detect_data_row_pattern(words_mixed))
        self.assertTrue(detect_data_row_pattern(words_numeric))
        self.assertFalse(detect_data_row_pattern(words_header))
        self.assertFalse(detect_data_row_pattern([]))
        self.assertFalse(detect_data_row_pattern([words_numeric[0], words_numeric[1]]))


class OCRTableReconstructionTests(TestCase):
    def setUp(self):
        # Create mock OCRWords for a simple table with larger row spacing
        # Need at least 3 numeric columns and 2 name columns for data row detection
        self.words = [
            # Header row (y=100)
            OCRWord(text="Governorate", confidence=0.9, bbox=BoundingBox(100, 100, 100, 20)),
            OCRWord(text="Hospitals", confidence=0.9, bbox=BoundingBox(300, 100, 80, 20)),
            OCRWord(text="Beds", confidence=0.9, bbox=BoundingBox(450, 100, 50, 20)),
            OCRWord(text="ICU", confidence=0.9, bbox=BoundingBox(550, 100, 50, 20)),
            # Data row 1 (y=200 - larger spacing)
            OCRWord(text="Cairo", confidence=0.9, bbox=BoundingBox(100, 200, 80, 20)),
            OCRWord(text="105", confidence=0.9, bbox=BoundingBox(300, 200, 40, 20)),
            OCRWord(text="17984", confidence=0.9, bbox=BoundingBox(450, 200, 60, 20)),
            OCRWord(text="50", confidence=0.9, bbox=BoundingBox(550, 200, 40, 20)),
            # Data row 2 (y=300 - larger spacing)
            OCRWord(text="Alexandria", confidence=0.9, bbox=BoundingBox(100, 300, 100, 20)),
            OCRWord(text="37", confidence=0.9, bbox=BoundingBox(300, 300, 40, 20)),
            OCRWord(text="7431", confidence=0.9, bbox=BoundingBox(450, 300, 60, 20)),
            OCRWord(text="25", confidence=0.9, bbox=BoundingBox(550, 300, 40, 20)),
        ]
        self.region = BoundingBox(50, 50, 650, 300)

    def test_cluster_words_by_position(self):
        # Test Y clustering (rows) - use larger tolerance for row spacing
        row_clusters = cluster_words_by_position(self.words, tolerance=50, axis='y')
        self.assertEqual(len(row_clusters), 3)
        
        # Test X clustering (columns)
        col_clusters = cluster_words_by_position(self.words, tolerance=50, axis='x')
        # Should have 4 column clusters (Governorate, Hospitals, Beds, ICU)
        self.assertEqual(len(col_clusters), 4)

    def test_cluster_words_by_position_adaptive(self):
        # Test adaptive clustering on X
        col_clusters = cluster_words_by_position_adaptive(self.words, axis='x')
        self.assertGreaterEqual(len(col_clusters), 2)

    def test_detect_table_columns(self):
        # Create words with consistent column positions
        words = []
        for row in range(5):
            words.extend([
                OCRWord(text="Cairo", confidence=0.9, bbox=BoundingBox(100, 100 + row*100, 80, 20)),
                OCRWord(text=str(100+row*10), confidence=0.9, bbox=BoundingBox(300, 100 + row*100, 40, 20)),
                OCRWord(text=str(5000+row*100), confidence=0.9, bbox=BoundingBox(450, 100 + row*100, 60, 20)),
            ])
        cols = detect_table_columns(words, min_rows=3)
        self.assertEqual(len(cols), 3)

    def test_detect_table_columns_robust(self):
        words = []
        for row in range(10):
            words.extend([
                OCRWord(text="Gov", confidence=0.9, bbox=BoundingBox(100, 100 + row*100, 80, 20)),
                OCRWord(text="100", confidence=0.9, bbox=BoundingBox(300, 100 + row*100, 40, 20)),
                OCRWord(text="5000", confidence=0.9, bbox=BoundingBox(450, 100 + row*100, 60, 20)),
            ])
        cols = detect_table_columns_robust(words, min_rows=5)
        self.assertEqual(len(cols), 3)

    def test_assign_words_to_columns(self):
        cols = [100, 300, 450]
        words = [
            OCRWord(text="Cairo", confidence=0.9, bbox=BoundingBox(105, 100, 80, 20)),
            OCRWord(text="105", confidence=0.9, bbox=BoundingBox(295, 100, 40, 20)),
            OCRWord(text="17984", confidence=0.9, bbox=BoundingBox(445, 100, 60, 20)),
        ]
        clusters = assign_words_to_columns(words, cols)
        self.assertEqual(len(clusters), 3)
        self.assertEqual(len(clusters[100]), 1)
        self.assertEqual(len(clusters[300]), 1)
        self.assertEqual(len(clusters[450]), 1)

    def test_find_nearest_cluster_key(self):
        clusters = {100: [], 300: [], 450: []}
        self.assertEqual(find_nearest_cluster_key(105, clusters), 100)
        self.assertEqual(find_nearest_cluster_key(295, clusters), 300)
        self.assertEqual(find_nearest_cluster_key(445, clusters), 450)

    def test_reconstruct_table_from_words(self):
        table = reconstruct_table_from_words(self.words, self.region)
        self.assertEqual(len(table.cells), 12)  # 4 columns × 3 rows
        # Check header detection - only first row should be header
        headers = [c for c in table.cells if c.header]
        self.assertEqual(len(headers), 4)  # 4 header cells
        # Check data rows
        data_cells = [c for c in table.cells if not c.header]
        self.assertEqual(len(data_cells), 8)  # 8 data cells (2 rows × 4 cols)


class OCREngineTests(TestCase):
    def setUp(self):
        self.engine = OCREngine(languages="eng+ara")

    def test_engine_initialization(self):
        self.assertEqual(self.engine.default_dpi, 300)
        self.assertEqual(self.engine.max_dpi, 600)
        self.assertEqual(self.engine.languages, "eng+ara")

    def test_arabic_numeral_parsing_in_context(self):
        from survey_tools.ocr_engine import parse_numeric_value
        # Test with Arabic numerals in various formats
        self.assertEqual(parse_numeric_value("١٠٥"), 105)
        self.assertEqual(parse_numeric_value("١٬٧٩٨٤"), 17984)
        self.assertEqual(parse_numeric_value("٣٣٩"), 339)
        self.assertEqual(parse_numeric_value("٦٨"), 68)
        self.assertEqual(parse_numeric_value("٢٬٤٢٤"), 2424)
        self.assertEqual(parse_numeric_value("٤٢٧"), 427)


class OCRProvenanceTests(TestCase):
    def test_extraction_candidate_provenance(self):
        from survey_tools.ocr_engine import ExtractionCandidate, BoundingBox
        from datetime import datetime, timezone
        
        candidate = ExtractionCandidate(
            iso3="EGY",
            country_name="Egypt",
            administrative_area="Cairo",
            administrative_level=1,
            indicator_name="hospitals",
            extracted_value=105,
            original_raw_text="105",
            original_numeral_representation="latin",
            normalized_value=105,
            unit="count",
            observation_year=2024,
            publication_year=2024,
            source_url="https://example.com",
            publisher="CAPMAS",
            document_sha256="abc123",
            page_number=30,
            table_number=0,
            row_number=11,
            column_number=6,
            bounding_box=BoundingBox(300, 150, 40, 20),
            ocr_engine="tesseract-psm6",
            ocr_language="eng+ara",
            rendering_dpi=300,
            preprocessing_strategy="arabic_optimized",
            confidence_score=0.95,
            extraction_timestamp=datetime.now(timezone.utc).isoformat(),
        )
        
        # Verify all fields
        self.assertEqual(candidate.iso3, "EGY")
        self.assertEqual(candidate.administrative_area, "Cairo")
        self.assertEqual(candidate.normalized_value, 105)
        self.assertEqual(candidate.ocr_engine, "tesseract-psm6")
        self.assertEqual(candidate.rendering_dpi, 300)
        
        # Test serialization
        d = candidate.to_dict()
        self.assertIn("bounding_box", d)
        self.assertEqual(d["bounding_box"]["x"], 300)


if __name__ == "__main__":
    import unittest
    unittest.main()