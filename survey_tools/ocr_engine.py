"""Advanced multilingual OCR engine for hospital statistics extraction.

This module provides:
- Image preprocessing pipeline (deskew, denoise, contrast enhancement, etc.)
- Multi-engine OCR support (Tesseract, with extensibility for others)
- Intelligent table reconstruction from OCR output
- Arabic and multilingual text processing
- Statistical validation of extracted values
- Extraction provenance tracking
"""

import json
import re
import subprocess
import tempfile
import unicodedata
from dataclasses import dataclass, field, asdict
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, Generator, List, Optional, Tuple, Union
from enum import Enum

try:
    import cv2
    import numpy as np
    from PIL import Image, ImageEnhance, ImageFilter, ImageOps
    CV2_AVAILABLE = True
    NUMPY_AVAILABLE = True
except ImportError:
    CV2_AVAILABLE = False
    NUMPY_AVAILABLE = False

try:
    import pytesseract
    PYTESSERACT_AVAILABLE = True
except ImportError:
    PYTESSERACT_AVAILABLE = False


class OCRBackend(Enum):
    TESSERACT = "tesseract"
    # Future: PADDLEOCR = "paddleocr"
    # Future: EASYOCR = "easyocr"


class PreprocessingStrategy(Enum):
    NONE = "none"
    BASIC = "basic"
    ENHANCED = "enhanced"
    ARABIC_OPTIMIZED = "arabic_optimized"
    TABLE_OPTIMIZED = "table_optimized"
    LOW_QUALITY = "low_quality"
    AUTO = "auto"


class DocumentType(Enum):
    NATIVE_PDF = "native_pdf"
    SCANNED_PDF = "scanned_pdf"
    IMAGE_ONLY_PDF = "image_only_pdf"
    MIXED_PDF = "mixed_pdf"
    IMAGE_JPEG = "image_jpeg"
    IMAGE_PNG = "image_png"
    UNKNOWN = "unknown"


@dataclass
class BoundingBox:
    x: int
    y: int
    width: int
    height: int
    page: int = 0

    def to_dict(self) -> Dict:
        return asdict(self)

    @property
    def center(self) -> Tuple[float, float]:
        return (self.x + self.width / 2, self.y + self.height / 2)

    def intersects(self, other: "BoundingBox") -> bool:
        return not (
            self.x + self.width < other.x
            or other.x + other.width < self.x
            or self.y + self.height < other.y
            or other.y + other.height < self.y
        )


@dataclass
class OCRWord:
    text: str
    confidence: float
    bbox: BoundingBox
    language: str = ""
    engine: str = "tesseract"

    def to_dict(self) -> Dict:
        d = asdict(self)
        d["bbox"] = self.bbox.to_dict()
        return d


@dataclass
class OCRLine:
    words: List[OCRWord]
    bbox: BoundingBox
    text: str = ""
    confidence: float = 0.0
    reading_order: int = 0
    direction: str = "ltr"  # ltr, rtl, mixed

    def __post_init__(self):
        if not self.text:
            self.text = " ".join(w.text for w in self.words)
        if self.words and not self.confidence:
            self.confidence = sum(w.confidence for w in self.words) / len(self.words)

    def to_dict(self) -> Dict:
        d = asdict(self)
        d["bbox"] = self.bbox.to_dict()
        d["words"] = [w.to_dict() for w in self.words]
        return d


@dataclass
class TableCell:
    row: int
    col: int
    text: str
    raw_text: str
    normalized_value: Optional[Union[int, float]] = None
    bbox: Optional[BoundingBox] = None
    header: bool = False
    merged: bool = False
    row_span: int = 1
    col_span: int = 1
    confidence: float = 0.0

    def to_dict(self) -> Dict:
        d = asdict(self)
        if self.bbox:
            d["bbox"] = self.bbox.to_dict()
        return d


@dataclass
class Table:
    cells: List[TableCell]
    bbox: Optional[BoundingBox] = None
    headers: List[str] = field(default_factory=list)
    page: int = 0
    table_id: int = 0
    confidence: float = 0.0
    continued_from: Optional[int] = None
    continues_to: Optional[int] = None

    def get_cell(self, row: int, col: int) -> Optional[TableCell]:
        for cell in self.cells:
            if cell.row == row and cell.col == col:
                return cell
        return None

    def get_row(self, row: int) -> List[TableCell]:
        return [c for c in self.cells if c.row == row]

    def get_col(self, col: int) -> List[TableCell]:
        return [c for c in self.cells if c.col == col]

    def to_dict(self) -> Dict:
        d = asdict(self)
        if self.bbox:
            d["bbox"] = self.bbox.to_dict()
        d["cells"] = [c.to_dict() for c in self.cells]
        return d


@dataclass
class ExtractionCandidate:
    iso3: str
    country_name: str
    administrative_area: str
    administrative_level: int
    indicator_name: str
    extracted_value: Optional[Union[int, float]]
    original_raw_text: str
    original_numeral_representation: str
    normalized_value: Optional[Union[int, float]]
    unit: str
    observation_year: Optional[int]
    publication_year: Optional[int]
    source_url: str
    publisher: str
    document_sha256: str
    page_number: int
    table_number: int
    row_number: int
    column_number: int
    bounding_box: Optional[BoundingBox]
    ocr_engine: str
    ocr_language: str
    rendering_dpi: int
    preprocessing_strategy: str
    confidence_score: float
    validation_results: Dict = field(default_factory=dict)
    review_status: str = "required"
    extraction_timestamp: str = ""
    warnings: List[str] = field(default_factory=list)
    document_year: str = ""
    layout: Dict = field(default_factory=dict)

    def to_dict(self) -> Dict:
        d = asdict(self)
        if self.bounding_box:
            d["bounding_box"] = self.bounding_box.to_dict()
        return d


@dataclass
class OCRResult:
    page: int
    engine: str
    language: str
    dpi: int
    preprocessing: str
    words: List[OCRWord]
    lines: List[OCRLine]
    tables: List[Table]
    processing_time: float
    confidence: float
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict:
        d = asdict(self)
        d["words"] = [w.to_dict() for w in self.words]
        d["lines"] = [l.to_dict() for l in self.lines]
        d["tables"] = [t.to_dict() for t in self.tables]
        return d


# Arabic numeral mappings
ARABIC_INDIC_DIGITS = "٠١٢٣٤٥٦٧٨٩"
EXTENDED_ARABIC_INDIC_DIGITS = "۰۱۲۳۴۵۶۷۸۹"
ARABIC_THOUSANDS_SEP = "٬"
ARABIC_DECIMAL_SEP = "٫"
LATIN_THOUSANDS_SEP = ","
LATIN_DECIMAL_SEP = "."

# Egyptian governorate Arabic to English mapping (for name normalization)
EGYPT_GOVERNORATES_AR_TO_EN = {
    "القاهرة": "Cairo",
    "الإسكندرية": "Alexandria",
    "بورسعيد": "Port Said",
    "السويس": "Suez",
    "الإسماعيلية": "Ismailia",
    "دمياط": "Damietta",
    "الدقهلية": "Dakahlia",
    "الشرقية": "Sharkia",
    "القليوبية": "Kalyoubia",
    "كفر الشيخ": "Kafr El Sheikh",
    "الغربية": "Gharbia",
    "المنوفية": "Menoufia",
    "البحيرة": "Behera",
    "الجيزة": "Giza",
    "بني سويف": "Beni Suef",
    "الفيوم": "Fayoum",
    "المنيا": "Menia",
    "أسيوط": "Asyut",
    "سوهاج": "Sohag",
    "قنا": "Qena",
    "أسوان": "Aswan",
    "مطروح": "Matrouh",
    "الوادي الجديد": "El Wadi El Gidid",
    "البحر الأحمر": "Red Sea",
    "شمال سيناء": "North Sinai",
    "جنوب سيناء": "South Sinai",
    "الأقصر": "Luxor",
    # Common OCR variants
    "القاهره": "Cairo",
    "الاسكندريه": "Alexandria",
    "الاسكندرية": "Alexandria",
    "بور سعيد": "Port Said",
    "السويس": "Suez",
    "الاسماعيليه": "Ismailia",
    "الاسماعيلية": "Ismailia",
    "دمياط": "Damietta",
    "الدقهليه": "Dakahlia",
    "الدقهلية": "Dakahlia",
    "الشرقيه": "Sharkia",
    "الشرقية": "Sharkia",
    "القليوبيه": "Kalyoubia",
    "القليوبية": "Kalyoubia",
    "كفر الشيخ": "Kafr El Sheikh",
    "كفرالشيخ": "Kafr El Sheikh",
    "الغربيه": "Gharbia",
    "الغربية": "Gharbia",
    "المنوفيه": "Menoufia",
    "المنوفية": "Menoufia",
    "البحيره": "Behera",
    "البحيرة": "Behera",
    "الجيزه": "Giza",
    "الجيزة": "Giza",
    "بني سويف": "Beni Suef",
    "بنى سويف": "Beni Suef",
    "الفيوم": "Fayoum",
    "المنيا": "Menia",
    "اسيوط": "Asyut",
    "أسيوط": "Asyut",
    "سوهاج": "Sohag",
    "قنا": "Qena",
    "اسوان": "Aswan",
    "أسوان": "Aswan",
    "مطروح": "Matrouh",
    "الوادي الجديد": "El Wadi El Gidid",
    "الوادى الجديد": "El Wadi El Gidid",
    "البحر الاحمر": "Red Sea",
    "البحر الأحمر": "Red Sea",
    "شمال سيناء": "North Sinai",
    "جنوب سيناء": "South Sinai",
    "الاقصر": "Luxor",
    "الأقصر": "Luxor",
    # Abbreviated OCR variants
    "القاه": "Cairo",
    "الاسك": "Alexandria",
    "السويس": "Suez",
    "الاسماع": "Ismailia",
    "الاسماعيل": "Ismailia",
    "الدقهل": "Dakahlia",
    "الشرقيه": "Sharkia",
    "القليوب": "Kalyoubia",
    "الغربية": "Gharbia",
    "المنوفيه": "Menoufia",
    "البحيرة": "Behera",
    "الجيزه": "Giza",
    "الجيز": "Giza",
    "المنيا": "Menia",
    "اسيوط": "Asyut",
    "سوهاج": "Sohag",
    "اسوان": "Aswan",
    "مطروح": "Matrouh",
    "الاقصر": "Luxor",
    " الاقصر": "Luxor",
    # English OCR variants and common misspellings
    "Alshargia": "Sharkia",
    "Alsharqia": "Sharkia",
    "Al Sharqia": "Sharkia",
    "Ash Sharqiyah": "Sharkia",
    "Bani Suef": "Beni Suef",
    "Bani Suwayf": "Beni Suef",
    "Beni Suwayf": "Beni Suef",
    "Bani Sweif": "Beni Suef",
    "Beni Sweif": "Beni Suef",
    "Al Wadi Al Jadid": "El Wadi El Gidid",
    "Al Wadi Al Gidid": "El Wadi El Gidid",
    "New Valley": "El Wadi El Gidid",
    "North Sina": "North Sinai",
    "South of Sinaa": "South Sinai",
    "South Sina": "South Sinai",
    "Luxour": "Luxor",
    "Luxur": "Luxor",
    "El Luxor": "Luxor",
    "Al Uqsur": "Luxor",
    "Al Menya": "Menia",
    "El Menya": "Menia",
    "El Minya": "Menia",
    "Al Minya": "Menia",
    "Al Fayoum": "Fayoum",
    "El Fayoum": "Fayoum",
    "Al Qalyubia": "Kalyoubia",
    "El Qalyubia": "Kalyoubia",
    "Al Qalyubiya": "Kalyoubia",
    "El Qalyubiya": "Kalyoubia",
    "Al Gharbia": "Gharbia",
    "El Gharbia": "Gharbia",
    "Al Dakahlia": "Dakahlia",
    "El Dakahlia": "Dakahlia",
    "Al Behera": "Behera",
    "El Behera": "Behera",
    "Al Menoufia": "Menoufia",
    "El Menoufia": "Menoufia",
    "Al Kafr El Sheikh": "Kafr El Sheikh",
    "El Kafr El Sheikh": "Kafr El Sheikh",
    "Al Ismailia": "Ismailia",
    "El Ismailia": "Ismailia",
    "Al Port Said": "Port Said",
    "El Port Said": "Port Said",
    "Al Suez": "Suez",
    "El Suez": "Suez",
    "Al Damietta": "Damietta",
    "El Damietta": "Damietta",
    "Al Red Sea": "Red Sea",
    "El Red Sea": "Red Sea",
    "Al Matrouh": "Matrouh",
    "El Matrouh": "Matrouh",
    "Al Aswan": "Aswan",
    "El Aswan": "Aswan",
    "Al Qena": "Qena",
    "El Qena": "Qena",
    "Al Sohag": "Sohag",
    "El Sohag": "Sohag",
    "Al Asyut": "Asyut",
    "El Asyut": "Asyut",
    "Al Menia": "Menia",
    "El Menia": "Menia",
    "Al Fayum": "Fayoum",
    "El Fayum": "Fayoum",
    "Al Bani Suef": "Beni Suef",
    "El Bani Suef": "Beni Suef",
    "Al Wadi El Gidid": "El Wadi El Gidid",
    "El Wadi El Gidid": "El Wadi El Gidid",
    "Al Sharkia": "Sharkia",
    "El Sharkia": "Sharkia",
    "Al Giza": "Giza",
    "El Giza": "Giza",
    "Al Cairo": "Cairo",
    "El Cairo": "Cairo",
    "Al Alexandria": "Alexandria",
    "El Alexandria": "Alexandria",
}

DIGIT_MAP = {}
for i, d in enumerate(ARABIC_INDIC_DIGITS):
    DIGIT_MAP[d] = str(i)
for i, d in enumerate(EXTENDED_ARABIC_INDIC_DIGITS):
    DIGIT_MAP[d] = str(i)
DIGIT_MAP[ARABIC_THOUSANDS_SEP] = LATIN_THOUSANDS_SEP
DIGIT_MAP[ARABIC_DECIMAL_SEP] = LATIN_DECIMAL_SEP

DIGIT_TRANSLATION = str.maketrans(DIGIT_MAP)


def normalize_arabic_numerals(text: str) -> str:
    """Convert Arabic-Indic and Extended Arabic-Indic digits to Latin digits."""
    return text.translate(DIGIT_TRANSLATION)


def normalize_arabic_text(text: str) -> str:
    """Normalize Arabic text: remove tatweel, normalize diacritics, etc."""
    # Remove tatweel (kashida)
    text = text.replace("ـ", "")
    # Normalize alef variants
    text = text.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")
    # Normalize teh marbuta
    text = text.replace("ة", "ه")
    # Normalize alef maksura
    text = text.replace("ى", "ي")
    # Remove diacritics (harakat)
    text = re.sub(r"[\u064B-\u065F\u0670]", "", text)
    return text


def normalize_egypt_governorate_name(name: str) -> str:
    """Normalize Egyptian governorate name to canonical English form."""
    if not name:
        return name
    
    from .ocr_layout import egypt
    return egypt().resolve(name)[0] or name


def detect_language(text: str) -> str:
    """Simple language detection based on script."""
    arabic_chars = len(re.findall(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]", text))
    latin_chars = len(re.findall(r"[A-Za-z]", text))
    cyrillic_chars = len(re.findall(r"[\u0400-\u04FF]", text))
    chinese_chars = len(re.findall(r"[\u4E00-\u9FFF]", text))
    japanese_chars = len(re.findall(r"[\u3040-\u309F\u30A0-\u30FF]", text))
    korean_chars = len(re.findall(r"[\uAC00-\uD7AF]", text))
    devanagari_chars = len(re.findall(r"[\u0900-\u097F]", text))
    bengali_chars = len(re.findall(r"[\u0980-\u09FF]", text))
    thai_chars = len(re.findall(r"[\u0E00-\u0E7F]", text))

    counts = {
        "ara": arabic_chars,
        "eng": latin_chars,
        "rus": cyrillic_chars,
        "chi_sim": chinese_chars,
        "jpn": japanese_chars,
        "kor": korean_chars,
        "hin": devanagari_chars,
        "ben": bengali_chars,
        "tha": thai_chars,
    }

    if not any(counts.values()):
        return "eng"

    return max(counts, key=counts.get)


def detect_document_type(pdf_path: Path, check) -> DocumentType:
    """Detect if PDF is native text, scanned, image-only, or mixed."""
    try:
        info = subprocess.run(
            ["pdfinfo", str(pdf_path)],
            capture_output=True,
            text=True,
            timeout=30,
            check=True,
        ).stdout

        pages_match = re.search(r"(?m)^Pages:\s*(\d+)", info)
        if not pages_match:
            return DocumentType.UNKNOWN
        total_pages = int(pages_match.group(1))

        # Check first few pages for text content
        text_pages = 0
        sample_pages = min(5, total_pages)
        for page_num in range(1, sample_pages + 1):
            check()
            text = subprocess.run(
                ["pdftotext", "-f", str(page_num), "-l", str(page_num), "-layout", str(pdf_path), "-"],
                capture_output=True,
                text=True,
                timeout=30,
                check=True,
            ).stdout
            # Count alphanumeric characters
            alnum_count = len(re.findall(r"[A-Za-z0-9\u0600-\u06FF]", text))
            if alnum_count > 50:
                text_pages += 1

        if text_pages == sample_pages:
            return DocumentType.NATIVE_PDF
        elif text_pages == 0:
            return DocumentType.IMAGE_ONLY_PDF
        else:
            return DocumentType.MIXED_PDF
    except Exception:
        return DocumentType.UNKNOWN


def assess_image_quality(image_path: Path) -> Dict[str, float]:
    """Assess image quality metrics."""
    if not CV2_AVAILABLE:
        return {"sharpness": 0.0, "contrast": 0.0, "noise": 0.0, "brightness": 0.0}

    try:
        img = cv2.imread(str(image_path), cv2.IMREAD_GRAYSCALE)
        if img is None:
            return {"sharpness": 0.0, "contrast": 0.0, "noise": 0.0, "brightness": 0.0}

        # Sharpness (Laplacian variance)
        laplacian = cv2.Laplacian(img, cv2.CV_64F)
        sharpness = laplacian.var()

        # Contrast (standard deviation)
        contrast = img.std()

        # Brightness (mean)
        brightness = img.mean()

        # Noise estimation (using median filter difference)
        median = cv2.medianBlur(img, 3)
        noise = cv2.absdiff(img, median).mean()

        return {
            "sharpness": float(sharpness),
            "contrast": float(contrast),
            "noise": float(noise),
            "brightness": float(brightness),
        }
    except Exception:
        return {"sharpness": 0.0, "contrast": 0.0, "noise": 0.0, "brightness": 0.0}


def select_preprocessing_strategy(quality: Dict[str, float], language: str) -> PreprocessingStrategy:
    """Automatically select preprocessing strategy based on image quality and language."""
    sharpness = quality.get("sharpness", 0)
    contrast = quality.get("contrast", 0)
    noise = quality.get("noise", 0)

    is_arabic = "ara" in language.lower()

    if sharpness < 100 or contrast < 30 or noise > 20:
        if is_arabic:
            return PreprocessingStrategy.ARABIC_OPTIMIZED
        return PreprocessingStrategy.LOW_QUALITY
    elif is_arabic:
        return PreprocessingStrategy.ARABIC_OPTIMIZED
    else:
        return PreprocessingStrategy.ENHANCED


def preprocess_image(
    image_path: Path,
    strategy: PreprocessingStrategy,
    output_path: Optional[Path] = None,
) -> Path:
    """Apply preprocessing pipeline to image."""
    if not CV2_AVAILABLE:
        # Fallback: just copy
        if output_path:
            import shutil
            shutil.copy2(image_path, output_path)
            return output_path
        return image_path

    img = cv2.imread(str(image_path))
    if img is None:
        raise ValueError(f"Could not read image: {image_path}")

    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

    if strategy == PreprocessingStrategy.NONE:
        processed = gray
    elif strategy == PreprocessingStrategy.BASIC:
        processed = basic_preprocess(gray)
    elif strategy == PreprocessingStrategy.ENHANCED:
        processed = enhanced_preprocess(gray)
    elif strategy == PreprocessingStrategy.ARABIC_OPTIMIZED:
        processed = arabic_optimized_preprocess(gray)
    elif strategy == PreprocessingStrategy.TABLE_OPTIMIZED:
        processed = table_optimized_preprocess(gray)
    elif strategy == PreprocessingStrategy.LOW_QUALITY:
        processed = low_quality_preprocess(gray)
    else:  # AUTO
        processed = enhanced_preprocess(gray)

    if output_path:
        cv2.imwrite(str(output_path), processed)
        return output_path
    else:
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
            cv2.imwrite(tmp.name, processed)
            return Path(tmp.name)


def _check_cv2() -> None:
    """Raise error if OpenCV is not available."""
    if not CV2_AVAILABLE:
        raise RuntimeError("OpenCV (cv2) is required for image preprocessing but not installed")


def basic_preprocess(img: "np.ndarray") -> "np.ndarray":
    """Basic preprocessing: denoise + threshold."""
    _check_cv2()
    # Denoise
    denoised = cv2.fastNlMeansDenoising(img, h=10)
    # Adaptive threshold
    binary = cv2.adaptiveThreshold(
        denoised, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 11, 2
    )
    return binary


def enhanced_preprocess(img: "np.ndarray") -> "np.ndarray":
    """Enhanced preprocessing: CLAHE + denoise + adaptive threshold + morphological."""
    _check_cv2()
    # CLAHE for contrast enhancement
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    enhanced = clahe.apply(img)

    # Denoise
    denoised = cv2.fastNlMeansDenoising(enhanced, h=10)

    # Adaptive threshold
    binary = cv2.adaptiveThreshold(
        denoised, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 15, 3
    )

    # Morphological operations to clean up
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (2, 2))
    cleaned = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, kernel)

    return cleaned


def arabic_optimized_preprocess(img: "np.ndarray") -> "np.ndarray":
    """Preprocessing optimized for Arabic text."""
    _check_cv2()
    # CLAHE with larger tiles for Arabic
    clahe = cv2.createCLAHE(clipLimit=3.0, tileGridSize=(16, 16))
    enhanced = clahe.apply(img)

    # Bilateral filter to preserve edges while denoising
    denoised = cv2.bilateralFilter(enhanced, 9, 75, 75)

    # Adaptive threshold with larger window for Arabic connected text
    binary = cv2.adaptiveThreshold(
        denoised, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 21, 5
    )

    # Morphological operations - horizontal kernel for Arabic baseline
    h_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 1))
    cleaned = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, h_kernel)

    # Vertical kernel for table lines
    v_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (1, 3))
    cleaned = cv2.morphologyEx(cleaned, cv2.MORPH_CLOSE, v_kernel)

    return cleaned


def table_optimized_preprocess(img: "np.ndarray") -> "np.ndarray":
    """Preprocessing optimized for table structure detection."""
    _check_cv2()
    # CLAHE
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    enhanced = clahe.apply(img)

    # Denoise
    denoised = cv2.fastNlMeansDenoising(enhanced, h=10)

    # Otsu threshold for better line detection
    _, binary = cv2.threshold(denoised, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)

    # Detect horizontal lines
    h_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (40, 1))
    h_lines = cv2.morphologyEx(binary, cv2.MORPH_OPEN, h_kernel)

    # Detect vertical lines
    v_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (1, 40))
    v_lines = cv2.morphologyEx(binary, cv2.MORPH_OPEN, v_kernel)

    # Combine lines
    table_structure = cv2.bitwise_or(h_lines, v_lines)

    # Invert for text (text should be black on white)
    text_mask = cv2.bitwise_not(binary)
    table_mask = cv2.bitwise_not(table_structure)

    # Combine: keep text and table structure
    result = cv2.bitwise_and(text_mask, table_mask)
    result = cv2.bitwise_not(result)

    return result


def low_quality_preprocess(img: "np.ndarray") -> "np.ndarray":
    """Aggressive preprocessing for low quality images."""
    _check_cv2()
    # Upscale 2x
    h, w = img.shape
    upscaled = cv2.resize(img, (w * 2, h * 2), interpolation=cv2.INTER_CUBIC)

    # Strong CLAHE
    clahe = cv2.createCLAHE(clipLimit=4.0, tileGridSize=(8, 8))
    enhanced = clahe.apply(upscaled)

    # Strong denoise
    denoised = cv2.fastNlMeansDenoising(enhanced, h=20, templateWindowSize=7, searchWindowSize=21)

    # Adaptive threshold
    binary = cv2.adaptiveThreshold(
        denoised, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 25, 5
    )

    # Morphological cleanup
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (2, 2))
    cleaned = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, kernel)
    cleaned = cv2.morphologyEx(cleaned, cv2.MORPH_OPEN, kernel)

    return cleaned


def deskew_image(img: "np.ndarray") -> Tuple["np.ndarray", float]:
    """Detect and correct skew angle."""
    _check_cv2()
    # Use minAreaRect on text contours
    _, binary = cv2.threshold(img, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    coords = np.column_stack(np.where(binary > 0))

    if len(coords) < 10:
        return img, 0.0

    rect = cv2.minAreaRect(coords)
    angle = rect[-1]

    if angle < -45:
        angle = 90 + angle

    if abs(angle) < 0.5:
        return img, 0.0

    # Rotate
    h, w = img.shape[:2]
    center = (w // 2, h // 2)
    M = cv2.getRotationMatrix2D(center, angle, 1.0)
    rotated = cv2.warpAffine(img, M, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)

    return rotated, angle


def detect_orientation(img: "np.ndarray") -> int:
    """Detect page orientation (0, 90, 180, 270 degrees)."""
    _check_cv2()
    # Use Tesseract's OSD (Orientation and Script Detection) if available
    # For now, use a simple heuristic based on text line angles
    _, binary = cv2.threshold(img, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)

    # Find horizontal lines (text lines)
    h_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (30, 1))
    h_lines = cv2.morphologyEx(binary, cv2.MORPH_OPEN, h_kernel)

    # Find vertical lines
    v_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (1, 30))
    v_lines = cv2.morphologyEx(binary, cv2.MORPH_OPEN, v_kernel)

    h_count = cv2.countNonZero(h_lines)
    v_count = cv2.countNonZero(v_lines)

    if h_count > v_count * 2:
        return 0  # Normal
    elif v_count > h_count * 2:
        return 90  # Rotated 90 degrees

    return 0


def render_pdf_page(
    pdf_path: Path,
    page_num: int,
    dpi: int,
    output_path: Path,
) -> Path:
    """Render a PDF page to image at specified DPI."""
    # Calculate scale factor for pdftoppm
    # pdftoppm uses 72 DPI as base, so scale-to = dpi * 72 / 72 = dpi
    # But pdftoppm's -scale-to expects pixel dimension, not DPI directly
    # For 300 DPI on A4 (595x842 pts), we need ~2480px width
    subprocess.run(
        [
            "pdftoppm",
            "-f", str(page_num),
            "-l", str(page_num),
            "-singlefile",
            "-scale-to", str(int(dpi * 8.27)),  # A4 width in inches * dpi
            "-png",
            str(pdf_path),
            str(output_path.with_suffix("")),
        ],
        check=True,
        timeout=60,
    )
    return output_path


def run_tesseract(
    image_path: Path,
    language: str,
    psm: int = 6,
    dpi: int = 300,
    config: Optional[str] = None,
) -> Tuple[str, List[OCRWord], List[OCRLine]]:
    """Run Tesseract OCR and return text, words, and lines with bounding boxes."""
    args = [
        "tesseract",
        str(image_path),
        "stdout",
        "-l", language,
        "--psm", str(psm),
        "--dpi", str(dpi),
    ]

    if config:
        args.extend(config.split())

    # Get detailed output with bounding boxes using TSV format
    args.extend(["-c", "tessedit_create_tsv=1"])

    result = subprocess.run(
        args,
        capture_output=True,
        text=True,
        timeout=120,
    )

    if result.returncode != 0:
        raise ValueError(f"Tesseract failed: {result.stderr}")

    # Parse TSV output for bounding boxes
    text, words, lines = parse_tsv(result.stdout, image_path)

    return text, words, lines


def parse_tsv(tsv: str, image_path: Path) -> Tuple[str, List[OCRWord], List[OCRLine]]:
    """Parse Tesseract TSV output to extract words and lines with bounding boxes."""
    words = []
    lines_dict = {}  # line_num -> list of words

    for line in tsv.strip().split('\n'):
        if not line or line.startswith('level'):
            continue
        parts = line.split('\t')
        if len(parts) < 12:
            continue
        
        try:
            level = int(parts[0])
            page_num = int(parts[1])
            block_num = int(parts[2])
            par_num = int(parts[3])
            line_num = int(parts[4])
            word_num = int(parts[5])
            left = int(parts[6])
            top = int(parts[7])
            width = int(parts[8])
            height = int(parts[9])
            conf = float(parts[10])
            text = parts[11] if len(parts) > 11 else ""
        except (ValueError, IndexError):
            continue

        # Only process word level (level 5)
        if level != 5:
            continue

        text = text.strip()
        if not text:
            continue

        word = OCRWord(
            text=text,
            confidence=conf / 100.0,
            bbox=BoundingBox(x=left, y=top, width=width, height=height),
        )
        words.append(word)

        # Group by line_num
        key = (page_num, block_num, par_num, line_num)
        if key not in lines_dict:
            lines_dict[key] = []
        lines_dict[key].append(word)

    # Create lines from grouped words
    lines = []
    for key, line_words in lines_dict.items():
        line_words.sort(key=lambda w: w.bbox.x)
        lines.append(create_line_from_words(line_words))

    # Sort lines by vertical position
    lines.sort(key=lambda l: l.bbox.y)

    # Extract plain text
    full_text = "\n".join(line.text for line in lines)

    return full_text, words, lines


def parse_hocr(hocr: str, image_path: Path) -> Tuple[str, List[OCRWord], List[OCRLine]]:
    """Parse hOCR output to extract words and lines with bounding boxes."""
    words = []
    lines = []

    # hOCR uses mixed quotes: <span class='ocrx_word' ... title='bbox x1 y1 x2 y2; x_wconf c'>text</span>
    word_pattern = re.compile(
        r"<span class='ocrx_word'[^>]*title='bbox (\d+) (\d+) (\d+) (\d+); x_wconf (\d+)'>([^<]+)</span>"
    )
    line_pattern = re.compile(
        r"<span class='ocr_line'[^>]*title='bbox (\d+) (\d+) (\d+) (\d+); x_wconf (\d+)'>"
    )

    for match in word_pattern.finditer(hocr):
        x1, y1, x2, y2, conf, text = match.groups()
        x1, y1, x2, y2 = int(x1), int(y1), int(x2), int(y2)
        conf = int(conf) / 100.0
        text = text.strip()
        if text:
            words.append(OCRWord(
                text=text,
                confidence=conf,
                bbox=BoundingBox(x=x1, y=y1, width=x2-x1, height=y2-y1),
            ))

    # Group words into lines based on vertical proximity
    if words:
        words.sort(key=lambda w: (w.bbox.y, w.bbox.x))
        current_line = []
        current_y = words[0].bbox.y
        line_tolerance = 15

        for word in words:
            if abs(word.bbox.y - current_y) > line_tolerance:
                if current_line:
                    lines.append(create_line_from_words(current_line))
                current_line = [word]
                current_y = word.bbox.y
            else:
                current_line.append(word)

        if current_line:
            lines.append(create_line_from_words(current_line))

    # Extract plain text
    full_text = "\n".join(line.text for line in lines)

    return full_text, words, lines


def create_line_from_words(words: List[OCRWord]) -> OCRLine:
    """Create an OCRLine from a list of words."""
    if not words:
        return OCRLine(words=[], bbox=BoundingBox(0, 0, 0, 0))

    x_min = min(w.bbox.x for w in words)
    y_min = min(w.bbox.y for w in words)
    x_max = max(w.bbox.x + w.bbox.width for w in words)
    y_max = max(w.bbox.y + w.bbox.height for w in words)

    bbox = BoundingBox(x=x_min, y=y_min, width=x_max - x_min, height=y_max - y_min)
    text = " ".join(w.text for w in words)
    confidence = sum(w.confidence for w in words) / len(words)

    # Detect direction
    arabic_count = sum(1 for w in words if re.search(r"[\u0600-\u06FF]", w.text))
    latin_count = sum(1 for w in words if re.search(r"[A-Za-z]", w.text))
    direction = "rtl" if arabic_count > latin_count else "ltr"

    return OCRLine(
        words=words,
        bbox=bbox,
        text=text,
        confidence=confidence,
        direction=direction,
    )


def detect_table_regions(words: List[OCRWord]) -> List[BoundingBox]:
    """Detect table regions from OCR words."""
    if not words or len(words) < 10:
        return []

    # Group words by approximate y position (rows)
    row_tolerance = 15
    y_positions = sorted(set(round(w.bbox.y / row_tolerance) * row_tolerance for w in words))
    
    # For each row, collect x positions of words
    row_x_positions = {}
    for y in y_positions:
        row_words = [w for w in words if abs(w.bbox.y - y) <= row_tolerance]
        if len(row_words) >= 3:  # At least 3 words per row for a table
            x_positions = sorted(set(round(w.bbox.x / 20) * 20 for w in row_words))
            row_x_positions[y] = x_positions

    if len(row_x_positions) < 3:
        return []

    # Check if columns align across rows (common x positions)
    all_x_sets = [set(xs) for xs in row_x_positions.values()]
    common_x = set.intersection(*all_x_sets) if all_x_sets else set()
    
    # Also check for partially aligned columns (at least 50% of rows share x position)
    x_counts = {}
    for xs in row_x_positions.values():
        for x in xs:
            x_counts[x] = x_counts.get(x, 0) + 1
    
    aligned_x = {x for x, count in x_counts.items() if count >= len(row_x_positions) * 0.5}
    
    if len(aligned_x) < 2:
        return []

    # Found table-like structure
    table_words = [w for w in words if any(abs(w.bbox.y - y) <= row_tolerance for y in row_x_positions)]
    if not table_words:
        return []

    x_min = min(w.bbox.x for w in table_words)
    y_min = min(w.bbox.y for w in table_words)
    x_max = max(w.bbox.x + w.bbox.width for w in table_words)
    y_max = max(w.bbox.y + w.bbox.height for w in table_words)

    return [BoundingBox(x=x_min, y=y_min, width=x_max-x_min, height=y_max-y_min)]


def detect_table_regions_from_lines(lines: List[OCRLine]) -> List[BoundingBox]:
    """Detect table regions from OCR lines (backward compatibility)."""
    all_words = []
    for line in lines:
        all_words.extend(line.words)
    return detect_table_regions(all_words)


def cluster_words_by_position(words: List[OCRWord], tolerance: int = 15, axis: str = 'y') -> Dict[int, List[OCRWord]]:
    """Cluster words by their x or y position."""
    if not words:
        return {}
    
    if axis == 'y':
        positions = [(w.bbox.y, w) for w in words]
    else:
        positions = [(w.bbox.x, w) for w in words]
    
    positions.sort(key=lambda p: p[0])
    
    clusters = {}
    current_cluster = [positions[0]]
    cluster_key = positions[0][0]
    
    for pos, word in positions[1:]:
        if pos - current_cluster[-1][0] <= tolerance:
            current_cluster.append((pos, word))
        else:
            clusters[cluster_key] = [w for _, w in current_cluster]
            current_cluster = [(pos, word)]
            cluster_key = pos
    
    if current_cluster:
        clusters[cluster_key] = [w for _, w in current_cluster]
    
    return clusters


def cluster_words_by_position_adaptive(words: List[OCRWord], axis: str = 'x') -> Dict[int, List[OCRWord]]:
    """Cluster words by position using adaptive tolerance based on gaps."""
    if not words:
        return {}
    
    if axis == 'y':
        positions = [(w.bbox.y, w) for w in words]
        base_tolerance = 15
    else:
        positions = [(w.bbox.x, w) for w in words]
        base_tolerance = 50  # Larger base tolerance for columns
    
    positions.sort(key=lambda p: p[0])
    
    # Calculate gaps between consecutive positions
    gaps = []
    for i in range(1, len(positions)):
        gaps.append(positions[i][0] - positions[i-1][0])
    
    if not gaps:
        return {positions[0][0]: [positions[0][1]]}
    
    # Use median gap as tolerance, but cap it
    median_gap = sorted(gaps)[len(gaps)//2]
    tolerance = max(base_tolerance, min(median_gap * 2, 100))
    
    clusters = {}
    current_cluster = [positions[0]]
    cluster_key = positions[0][0]
    
    for pos, word in positions[1:]:
        if pos - current_cluster[-1][0] <= tolerance:
            current_cluster.append((pos, word))
        else:
            clusters[cluster_key] = [w for _, w in current_cluster]
            current_cluster = [(pos, word)]
            cluster_key = pos
    
    if current_cluster:
        clusters[cluster_key] = [w for _, w in current_cluster]
    
    return clusters


def detect_table_columns(words: List[OCRWord], min_rows: int = 3) -> List[int]:
    """Detect consistent column positions across multiple rows."""
    # Group words by row (y position)
    row_clusters = cluster_words_by_position(words, tolerance=15, axis='y')
    
    # Collect x positions for each row
    row_x_positions = {}
    for row_y, row_words in row_clusters.items():
        if len(row_words) >= 3:  # Only consider rows with multiple words
            x_positions = sorted(set(w.bbox.x for w in row_words))
            row_x_positions[row_y] = x_positions
    
    if len(row_x_positions) < min_rows:
        return []
    
    # Count how many rows have a word at each x position (within tolerance)
    x_counts = {}
    for x_positions in row_x_positions.values():
        for x in x_positions:
            # Find existing cluster key within tolerance
            matched = False
            for key in x_counts:
                if abs(x - key) <= 30:
                    x_counts[key] += 1
                    matched = True
                    break
            if not matched:
                x_counts[x] = 1
    
    # Keep x positions that appear in at least min_rows rows
    column_positions = sorted([x for x, count in x_counts.items() if count >= min_rows])
    
    return column_positions


def detect_table_columns_robust(words: List[OCRWord], min_rows: int = 5) -> List[int]:
    """Robust column detection focusing on data rows with numeric content."""
    # Group words by row (y position)
    row_clusters = cluster_words_by_position(words, tolerance=15, axis='y')
    
    # Filter for data rows: rows that have numeric words
    data_row_x_positions = {}
    for row_y, row_words in row_clusters.items():
        # Check if row has numeric content
        has_numeric = any(parse_numeric_value(w.text) is not None for w in row_words)
        if has_numeric and len(row_words) >= 5:
            x_positions = sorted(set(round(w.bbox.x / 10) * 10 for w in row_words))
            data_row_x_positions[row_y] = x_positions
    
    if len(data_row_x_positions) < min_rows:
        # Fallback to regular detection
        return detect_table_columns(words, min_rows=min_rows)
    
    # Count x positions across data rows
    x_counts = {}
    for x_positions in data_row_x_positions.values():
        for x in x_positions:
            matched = False
            for key in x_counts:
                if abs(x - key) <= 20:
                    x_counts[key] += 1
                    matched = True
                    break
            if not matched:
                x_counts[x] = 1
    
    # Keep positions that appear in most data rows
    threshold = max(min_rows, len(data_row_x_positions) * 0.6)
    column_positions = sorted([x for x, count in x_counts.items() if count >= threshold])
    
    # Also check for consistent non-numeric columns (like governorate names)
    # Look at all words in data rows, not just numeric ones
    all_data_row_x = {}
    for row_y, row_words in row_clusters.items():
        has_numeric = any(parse_numeric_value(w.text) is not None for w in row_words)
        if has_numeric and len(row_words) >= 5:
            x_positions = sorted(set(round(w.bbox.x / 10) * 10 for w in row_words))
            all_data_row_x[row_y] = x_positions
    
    # Count all x positions in data rows
    all_x_counts = {}
    for x_positions in all_data_row_x.values():
        for x in x_positions:
            matched = False
            for key in all_x_counts:
                if abs(x - key) <= 20:
                    all_x_counts[key] += 1
                    matched = True
                    break
            if not matched:
                all_x_counts[x] = 1
    
    # Add positions that appear consistently but might not be numeric
    all_threshold = max(min_rows, len(all_data_row_x) * 0.5)
    for x, count in all_x_counts.items():
        if count >= all_threshold and x not in column_positions:
            column_positions.append(x)
    
    return sorted(column_positions)


def assign_words_to_columns(words: List[OCRWord], column_positions: List[int]) -> Dict[int, List[OCRWord]]:
    """Assign words to nearest column position."""
    if not column_positions:
        return {}
    
    clusters = {x: [] for x in column_positions}
    
    for word in words:
        # Find nearest column
        nearest_col = min(column_positions, key=lambda x: abs(word.bbox.x - x))
        if abs(word.bbox.x - nearest_col) <= 50:  # Max 50px from column
            clusters[nearest_col].append(word)
    
    # Keep all columns (even empty) for consistent indexing
    return clusters


def find_nearest_cluster_key(value: int, clusters: Dict[int, List]) -> Optional[int]:
    """Find the cluster key nearest to a value."""
    if not clusters:
        return None
    
    cluster_keys = sorted(clusters.keys())
    min_dist = float('inf')
    nearest_key = None
    
    for key in cluster_keys:
        dist = abs(value - key)
        if dist < min_dist:
            min_dist = dist
            nearest_key = key
    
    return nearest_key


def reconstruct_table_from_words(words: List[OCRWord], region: BoundingBox) -> Table:
    """Reconstruct table from OCR words within a region using word-level positioning."""
    # Filter words in region
    region_words = [
        w for w in words
        if (w.bbox.x >= region.x and w.bbox.y >= region.y and
            w.bbox.x + w.bbox.width <= region.x + region.width and
            w.bbox.y + w.bbox.height <= region.y + region.height)
    ]

    if not region_words:
        return Table(cells=[], bbox=region)

    # Detect consistent column positions across data rows
    column_positions = detect_table_columns_robust(region_words, min_rows=5)
    
    if not column_positions:
        # Fallback to regular detection
        column_positions = detect_table_columns(region_words, min_rows=3)
    
    if not column_positions:
        # Fallback to adaptive clustering
        column_positions = list(cluster_words_by_position_adaptive(region_words, axis='x').keys())
    
    # Cluster rows by y position
    row_clusters = cluster_words_by_position(region_words, tolerance=15, axis='y')
    # Assign words to detected columns
    col_clusters = assign_words_to_columns(region_words, column_positions)

    # Sort clusters
    sorted_rows = sorted(row_clusters.keys())
    sorted_cols = sorted(col_clusters.keys())

    # Identify header rows vs data rows using pattern detection
    header_row_indices = set()
    data_row_indices = set()
    
    for row_idx, row_y in enumerate(sorted_rows):
        row_words = row_clusters[row_y]
        if detect_data_row_pattern(row_words):
            data_row_indices.add(row_idx)
        elif not data_row_indices and any(is_header_text(w.text) for w in row_words):
            header_row_indices.add(row_idx)
    
    # If no data rows detected, fall back to header detection
    if not data_row_indices:
        for row_idx, row_y in enumerate(sorted_rows):
            row_words = row_clusters[row_y]
            if any(is_header_text(w.text) for w in row_words):
                header_row_indices.add(row_idx)
            else:
                data_row_indices.add(row_idx)

    cells = []
    for row_idx, row_y in enumerate(sorted_rows):
        row_words = row_clusters[row_y]
        is_header_row = row_idx in header_row_indices
        
        for word in row_words:
            # Find which column this word belongs to
            col_key = find_nearest_cluster_key(word.bbox.x, col_clusters)
            if col_key is not None:
                col_idx = sorted_cols.index(col_key)
                # Determine if header cell
                is_header = is_header_row
                cell = TableCell(
                    row=row_idx,
                    col=col_idx,
                    text=word.text,
                    raw_text=word.text,
                    bbox=word.bbox,
                    header=is_header,
                    confidence=word.confidence,
                )
                cells.append(cell)

    return Table(cells=cells, bbox=region)


def reconstruct_table(lines: List[OCRLine], region: BoundingBox) -> Table:
    """Reconstruct table from OCR lines within a region (backward compatibility)."""
    all_words = []
    for line in lines:
        all_words.extend(line.words)
    return reconstruct_table_from_words(all_words, region)


def is_header_text(text: str) -> bool:
    """Check if text looks like a table header."""
    from .hospital_semantics import terms

    return bool(re.search(
        r"\b(?:hospitals?|hospitales|hospitais|hopita(?:l|ux)|krankenhauser|beds?|betten|camas?|lits?|icu|governorates?|regions?|province|district|year[s]?|annee|ano|jahr|total|government|private|public|number|count)\b"
        r"|مستشف|محافظ|اسر[ةه]|حكوم|الخاص|اجمالي|المجموع|السنة|العام|البيان|عدد|病院|病床",
        terms(text)
    ))


def is_data_row_text(text: str) -> bool:
    """Check if text looks like a data cell (numeric or name)."""
    # Numeric values
    if parse_numeric_value(text) is not None:
        return True
    # Names (non-numeric, non-header)
    return not is_header_text(text)


def detect_data_row_pattern(row_words: List[OCRWord]) -> bool:
    """Check if a row has the data pattern: names + numeric columns."""
    if len(row_words) < 3:
        return False
    
    texts = [w.text for w in row_words]
    numeric_count = sum(1 for t in texts if parse_numeric_value(t) is not None)
    name_count = sum(1 for t in texts if any(c.isalpha() for c in t) and not is_header_text(t))
    
    # Data row: at least 1 name and 2 numeric columns (hospital tables typically have 1 name + multiple numeric cols)
    return name_count >= 1 and numeric_count >= 2


def cluster_positions(positions: List[int], tolerance: int = 10) -> Dict[int, List]:
    """Cluster positions into groups within tolerance."""
    if not positions:
        return {}

    sorted_pos = sorted(set(positions))
    clusters = {}
    current_cluster = [sorted_pos[0]]
    cluster_key = sorted_pos[0]

    for pos in sorted_pos[1:]:
        if pos - current_cluster[-1] <= tolerance:
            current_cluster.append(pos)
        else:
            clusters[cluster_key] = current_cluster
            current_cluster = [pos]
            cluster_key = pos

    if current_cluster:
        clusters[cluster_key] = current_cluster

    return clusters


def find_nearest_cluster(value: int, clusters: Dict[int, List]) -> Optional[int]:
    """Find the cluster index nearest to a value."""
    if not clusters:
        return None

    cluster_keys = sorted(clusters.keys())
    min_dist = float('inf')
    nearest_idx = None

    for idx, key in enumerate(cluster_keys):
        dist = abs(value - key)
        if dist < min_dist:
            min_dist = dist
            nearest_idx = idx

    return nearest_idx


def parse_numeric_value(text: str, decimal_sep: str = ".") -> Optional[Union[int, float]]:
    """Parse numeric value from text, handling various formats."""
    if not text:
        return None

    # Keep Arabic punctuation distinct until the locale is known.
    text = text.strip()
    original = text
    text = normalize_arabic_numerals(text)

    # Handle missing value indicators
    missing_indicators = ["..", "...", "—", "–", "-", "NA", "N/A", "n/a", "null", "NULL", "—", "–"]
    if text in missing_indicators:
        return None

    if decimal_sep not in (".", ",") or len(text)>64:
        return None
    # Legacy OCR tokens sometimes have an irregular Arabic grouping mark.
    # Keep the decoder compatible. Final count acceptance uses strict integer().
    if re.fullmatch(r"\d{1,3}٬\d{4}",original):
        return int(original.replace("٬",""))
    sep = "," if decimal_sep == "." else "."
    text=original.replace("٬", sep).replace("٫", decimal_sep).replace("\u00a0", " ").replace("\u202f", " ")
    text=normalize_arabic_numerals(text)
    if not re.fullmatch(
        rf"[+-]?(?:[0-9]+|[0-9]{{1,3}}(?P<group>[{re.escape(sep)} ])[0-9]{{3}}(?:(?P=group)[0-9]{{3}})*)(?:{re.escape(decimal_sep)}[0-9]+)?",text
    ):
        return None
    raw=text.replace(sep,"").replace(" ","").replace(decimal_sep,".")
    return float(raw) if "." in raw else int(raw)


def validate_hospital_statistics(
    candidates: List[ExtractionCandidate],
) -> List[ExtractionCandidate]:
    """Apply statistical validation rules to hospital extraction candidates."""
    from datetime import date

    from .hospital_extract import reference_year

    validated = []

    for candidate in candidates:
        warnings = []
        validation_results = {"layout": candidate.layout} if candidate.layout else {}

        if candidate.layout.get("incomplete_passes"):
            warnings.append("Incomplete OCR passes. Retry before use")

        # Check for reasonable hospital counts
        if candidate.normalized_value is not None:
            val = candidate.normalized_value
            if val < 0:
                warnings.append("Negative hospital count")
                validation_results["negative_count"] = True
            elif val > 100000:
                warnings.append("Implausibly high hospital count")
                validation_results["implausible_high"] = True
            elif val == 0:
                warnings.append("Zero hospital count - verify if missing or explicit zero")
                validation_results["zero_count"] = True

        candidate.observation_year = reference_year(candidate.observation_year)
        if candidate.observation_year is not None:
            current_year = date.today().year
            if candidate.observation_year > current_year:
                warnings.append(f"Future observation year: {candidate.observation_year}")
                validation_results["future_year"] = True
            elif candidate.observation_year < 1900:
                warnings.append(f"Historical observation year: {candidate.observation_year}")
                validation_results["historical_year"] = True

        # Check confidence
        if candidate.confidence_score < 0.7:
            warnings.append(f"Low OCR confidence: {candidate.confidence_score:.2f}")
            validation_results["low_confidence"] = True

        # Check for footnote markers in raw text
        footnote_markers = ["*", "†", "‡", "§", "¶", "#", "①", "②", "③", "④", "⑤"]
        if any(marker in candidate.original_raw_text for marker in footnote_markers):
            warnings.append("Footnote marker detected in raw text")
            validation_results["footnote_marker"] = True

        candidate.validation_results = validation_results
        candidate.warnings = warnings
        validated.append(candidate)

    return validated


def create_extraction_candidate(
    table: Table,
    cell: TableCell,
    row_header: Optional[str],
    col_header: Optional[str],
    context: Dict,
) -> ExtractionCandidate:
    """Create an extraction candidate from a table cell with full provenance."""
    from datetime import datetime, timezone

    # Determine value and normalization
    raw_text = cell.raw_text
    normalized = parse_numeric_value(raw_text, context.get("decimal", "."))

    # Determine numeral representation
    numeral_repr = "arabic_indic" if re.search(r"[\u0660-\u0669\u06F0-\u06F9]", raw_text) else "latin"

    return ExtractionCandidate(
        iso3=context.get("iso3", ""),
        country_name=context.get("country_name", ""),
        administrative_area=context.get("area", ""),
        administrative_level=context.get("admin_level", 0),
        indicator_name=context.get("indicator", "hospitals"),
        extracted_value=normalized,
        original_raw_text=raw_text,
        original_numeral_representation=numeral_repr,
        normalized_value=normalized,
        unit=context.get("unit", "count"),
        observation_year=context.get("year"),
        publication_year=context.get("pub_year"),
        source_url=context.get("source_url", ""),
        publisher=context.get("publisher", ""),
        document_sha256=context.get("sha256", ""),
        page_number=context.get("page", 0),
        table_number=context.get("table_id", 0),
        row_number=cell.row,
        column_number=cell.col,
        bounding_box=cell.bbox,
        ocr_engine=context.get("ocr_engine", "tesseract"),
        ocr_language=context.get("ocr_language", "eng"),
        rendering_dpi=context.get("dpi", 300),
        preprocessing_strategy=context.get("preprocessing", "enhanced"),
        confidence_score=cell.confidence,
        extraction_timestamp=datetime.now(timezone.utc).isoformat(),
    )


def pdf_length(path):
    info = subprocess.run(["pdfinfo", str(path)], capture_output=True, text=True,
                          timeout=30, check=True).stdout
    match = re.search(r"(?m)^Pages:\s*(\d+)", info)
    if not match:
        raise ValueError("Cannot determine PDF length")
    return int(match.group(1))


class OCREngine:
    """Main OCR engine orchestrating the full pipeline."""

    def __init__(
        self,
        default_dpi: int = 300,
        max_dpi: int = 600,
        languages: str = "eng+ara",
        engines: List[OCRBackend] = None,
    ):
        self.default_dpi = default_dpi
        self.max_dpi = max_dpi
        self.languages = languages
        self.engines = engines or [OCRBackend.TESSERACT]
        self.check_fn = lambda: None

    def set_check_function(self, fn):
        self.check_fn = fn

    def process_pdf(
        self,
        pdf_path: Path,
        pages: Optional[List[int]] = None,
        ocr_mode: str = "auto",
        strategy: PreprocessingStrategy = PreprocessingStrategy.AUTO,
        layout_iso: Optional[str] = None,
    ) -> Generator[OCRResult, None, None]:
        """Process PDF pages through the OCR pipeline."""
        self.check_fn()
        if not re.fullmatch(r"[a-zA-Z_]+(?:[+][a-zA-Z_]+)*", self.languages):
            raise ValueError("Invalid OCR languages")

        total_pages = getattr(self, "page_count", None) or pdf_length(pdf_path)
        requested = range(1, total_pages + 1) if pages is None else tuple(pages)
        if (not requested or len(requested) > 500 or
                any(type(p) is not int or not 1 <= p <= total_pages for p in requested)):
            raise ValueError("Select up to 500 valid PDF pages")
        page_numbers = sorted(set(requested))

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)

            for page_num in page_numbers:
                self.check_fn()

                # Try native text extraction first
                if ocr_mode != "always":
                    text = subprocess.run(
                        ["pdftotext", "-f", str(page_num), "-l", str(page_num), "-layout", str(pdf_path), "-"],
                        capture_output=True,
                        text=True,
                        timeout=30,
                        check=True,
                    ).stdout

                    if ocr_mode == "never" or (
                        ocr_mode == "auto" and len(re.findall(r"\d", text)) >= 3 and any(c.isalpha() for c in text)
                    ):
                        # Native text is sufficient
                        yield OCRResult(
                            page=page_num,
                            engine="pdf-text",
                            language="native",
                            dpi=0,
                            preprocessing="none",
                            words=[],
                            lines=[],
                            tables=[],
                            processing_time=0.0,
                            confidence=1.0,
                        )
                        continue

                # Render page at multiple DPIs and select best
                from .ocr_layout import key, layout, rank
                alternate_labels = []
                best_rank = (0, 0, 0)
                failures = []
                best_result = None
                best_confidence = 0.0

                # Use fewer DPI options for speed (300 and 400 are typically best for tables)
                for dpi in [300, 400]:
                    if dpi > self.max_dpi:
                        break

                    self.check_fn()
                    img_path = tmp_path / f"page_{page_num}_{dpi}.png"

                    try:
                        render_pdf_page(pdf_path, page_num, dpi, img_path)
                    except subprocess.SubprocessError as exc:
                        failures.append(str(exc)[:300])
                        continue

                    # Preserve a raw pass. Adaptive binarization can erase headers,
                    # especially French year columns and Arabic bilingual totals.
                    prep_strategy = strategy
                    if not CV2_AVAILABLE or (strategy == PreprocessingStrategy.AUTO and dpi == 300):
                        prep_strategy = PreprocessingStrategy.NONE
                    elif strategy == PreprocessingStrategy.AUTO:
                        prep_strategy = select_preprocessing_strategy(
                            assess_image_quality(img_path), self.languages
                        )
                    processed_path = img_path
                    if prep_strategy != PreprocessingStrategy.NONE:
                        processed_path = tmp_path / f"page_{page_num}_{dpi}_processed.png"
                        preprocess_image(img_path, prep_strategy, processed_path)

                    # Run OCR with fewer PSM modes for speed (6 and 4 are best for tables)
                    for psm in [6, 4]:
                        self.check_fn()
                        try:
                            text, words, lines = run_tesseract(
                                processed_path,
                                self.languages,
                                psm=psm,
                                dpi=dpi,
                            )

                            # Detect tables
                            table_regions = detect_table_regions(words)
                            tables = []
                            for i, region in enumerate(table_regions):
                                table = reconstruct_table_from_words(words, region)
                                table.page = page_num
                                table.table_id = i
                                tables.append(table)

                            # Calculate average confidence
                            avg_conf = sum(w.confidence for w in words) / len(words) if words else 0.0
                            
                            # Score table structure quality
                            table_score = 0.0
                            for table in tables:
                                # Base score for having a table detected
                                table_score += 0.5
                                # Prefer tables with 7+ columns (typical for hospital tables)
                                max_col = max((c.col for c in table.cells), default=0)
                                if max_col >= 6:
                                    table_score += 1.0
                                # Prefer tables with consistent row structure
                                data_cells = [c for c in table.cells if not c.header]
                                if data_cells:
                                    row_col_counts = {}
                                    for cell in data_cells:
                                        row_col_counts[cell.row] = row_col_counts.get(cell.row, 0) + 1
                                    col_counts = list(row_col_counts.values())
                                    if col_counts:
                                        # Consistent column count across rows
                                        if len(set(col_counts)) == 1:
                                            table_score += 0.5

                            # Combined score: confidence * table_structure_bonus
                            combined_score = avg_conf * (1.0 + table_score * 0.2)

                            result = OCRResult(
                                page=page_num,
                                engine=f"tesseract-psm{psm}",
                                language=self.languages,
                                dpi=dpi,
                                preprocessing=prep_strategy.value,
                                words=words,
                                lines=lines,
                                tables=tables,
                                processing_time=0.0,  # TODO: measure
                                confidence=combined_score,
                            )

                            if layout_iso:
                                alternate_labels.append((dpi, psm, lines))
                            quality_rank = (
                                rank(layout(result, layout_iso))
                                if layout_iso
                                else (0, 0, 0)
                            )
                            if (quality_rank, combined_score) > (
                                best_rank,
                                best_confidence,
                            ):
                                best_rank = quality_rank
                                best_confidence = combined_score
                                best_result = result

                        except (ValueError, subprocess.SubprocessError) as exc:
                            failures.append(str(exc)[:300])
                            continue

                # Shaded header bars sometimes disappear entirely in both PSMs.
                if best_result and layout_iso and not best_rank[0]:
                    heading = key(" ".join(l.text for l in best_result.lines[:5]))
                    if "healthfacilities" in heading and "region" in heading:
                        self.check_fn()
                        fallback = tmp_path / "contrast"
                        subprocess.run(
                            [
                                "pdftoppm",
                                "-f",
                                str(page_num),
                                "-l",
                                str(page_num),
                                "-scale-to",
                                str(int(300 * 8.27)),
                                "-gray",
                                "-singlefile",
                                str(pdf_path),
                                str(fallback),
                            ],
                            check=True,
                            timeout=60,
                        )
                        pgm = fallback.with_suffix(".pgm")
                        magic, size, scale, pixels = pgm.read_bytes().split(b"\n", 3)
                        if magic != b"P5" or scale != b"255":
                            raise ValueError("Unsupported grayscale raster")
                        lut = bytes(0 if i < 100 else 255 for i in range(256))
                        pgm.write_bytes(
                            b"\n".join((magic, size, scale, pixels.translate(lut)))
                        )
                        self.check_fn()
                        _, words, lines = run_tesseract(
                            pgm, self.languages, psm=6, dpi=300
                        )
                        trial = OCRResult(
                            page_num,
                            "tesseract-psm6",
                            self.languages,
                            300,
                            "contrast-100",
                            words,
                            lines,
                            [],
                            0.0,
                            sum(w.confidence for w in words) / max(1, len(words)),
                        )
                        trial.other_passes = alternate_labels
                        if layout(trial, layout_iso):
                            best_result = trial
                        else:
                            raise ValueError(
                                f"Unresolved facility columns on page {page_num}"
                            )
                if best_result:
                    if failures and hasattr(self, "report_event"):
                        self.report_event("degraded", failures=len(failures))
                        best_result.warnings.append("Some OCR passes failed")
                    yield best_result
                else:
                    yield OCRResult(
                        page=page_num,
                        engine="failed",
                        language=self.languages,
                        dpi=0,
                        preprocessing="none",
                        words=[],
                        lines=[],
                        tables=[],
                        processing_time=0.0,
                        confidence=0.0,
                        warnings=failures or ["No readable OCR words"],
                    )

    def extract_candidates(
        self,
        pdf_path: Path,
        context: Dict,
        pages: Optional[List[int]] = None,
        ocr_mode: str = "always",
    ) -> List[ExtractionCandidate]:
        candidates, empty = self.collect(pdf_path, context, pages, ocr_mode)
        if context.get("iso3")=="EGY":
            from .ocr_layout import corroborate
            corroborate(pdf_path,candidates,self.check_fn)
        return self.finalize(candidates, empty)

    def collect(self, pdf_path, context, pages, ocr_mode="always"):
        """Page-local evidence, before any cross-page inference."""
        from .hospital_extract import reference_year

        context = dict(context, year=reference_year(context.get("year")))
        all_candidates = []
        empty_pages = []

        from .ocr_layout import layout

        iso = context.get("iso3") if context.get("column") is None else None
        for ocr_result in self.process_pdf(
            pdf_path, pages, ocr_mode=ocr_mode, layout_iso=iso
        ):
            self.check_fn()

            if ocr_result.engine == "failed":
                detail = " / ".join(dict.fromkeys(ocr_result.warnings))
                raise ValueError(
                    f"Enhanced OCR failed on page {ocr_result.page}: {detail}"
                )
            start = len(all_candidates)
            context["ocr_engine"] = ocr_result.engine
            context["ocr_language"] = ocr_result.language
            context["dpi"] = ocr_result.dpi
            context["preprocessing"] = ocr_result.preprocessing
            context["page"] = ocr_result.page

            aligned = layout(ocr_result, iso) if iso else []
            if aligned:
                for row, col, w, label, area, date, meta in aligned:
                    self.check_fn()
                    cell = TableCell(
                        row, col, w.text, w.text, bbox=w.bbox, confidence=w.confidence
                    )
                    info = dict(
                        context,
                        area=area,
                        indicator=label.strip(),
                        table_id=ocr_result.page,
                        year=int(date) if date else context.get("year"),
                    )
                    candidate = create_extraction_candidate(
                        Table([]), cell, area, label, info
                    )
                    candidate.document_year = date
                    candidate.layout = meta
                    all_candidates.append(candidate)
                continue
            # A reviewed numeric column supersedes heuristic column selection.
            tables = ocr_result.tables if context.get("column") is None else ()
            for table in tables:
                context["table_id"] = table.table_id

                # Identify header rows and build column header map
                header_cells = [c for c in table.cells if c.header]
                if not header_cells:
                    continue

                # Find header rows (exclude total/summary rows)
                header_row_indices = sorted(set(c.row for c in header_cells))
                
                # Filter out total/summary rows from header rows
                filtered_header_rows = []
                for row_idx in header_row_indices:
                    row_header_cells = [c for c in header_cells if c.row == row_idx]
                    row_text = " ".join(c.text for c in row_header_cells)
                    # Skip rows that look like totals
                    if not any(kw in row_text.lower() for kw in ['total', 'الإجمالي', 'sum', 'مجموع']):
                        filtered_header_rows.append(row_idx)
                
                if not filtered_header_rows:
                    filtered_header_rows = header_row_indices
                
                # Combine multi-row headers: if adjacent rows have complementary headers, merge them
                combined_header_rows = []
                i = 0
                while i < len(filtered_header_rows):
                    row_idx = filtered_header_rows[i]
                    row_header_cells = [c for c in header_cells if c.row == row_idx]
                    # Check if next row has headers for columns not covered by this row
                    if i + 1 < len(filtered_header_rows):
                        next_row_idx = filtered_header_rows[i + 1]
                        next_row_cells = [c for c in header_cells if c.row == next_row_idx]
                        # If this row has few cells and next row fills gaps, combine them
                        this_cols = set(c.col for c in row_header_cells)
                        next_cols = set(c.col for c in next_row_cells)
                        if len(this_cols) < 4 and len(next_cols) > len(this_cols):
                            # Combine these two rows
                            combined_row_idx = row_idx
                            i += 2  # Skip next row
                        else:
                            combined_row_idx = row_idx
                            i += 1
                    else:
                        combined_row_idx = row_idx
                        i += 1
                    combined_header_rows.append(combined_row_idx)

                # Use combined header rows, last one is the main header
                last_header_row = (
                    combined_header_rows[-1]
                    if combined_header_rows
                    else (filtered_header_rows[-1] if filtered_header_rows else 0)
                )

                # Column headers from all header rows (prefer explicit labels)
                col_headers = {}
                for h in header_cells:
                    if h.row in filtered_header_rows and h.col not in col_headers:
                        col_headers[h.col] = h.text

                # An unlabeled small integer is not evidence of a hospital.
                from .hospital_extract import EXCLUDE, HOSPITAL

                candidates = [
                    index
                    for index, text in col_headers.items()
                    if HOSPITAL.search(text) and not EXCLUDE.search(text)
                ]
                if len(candidates) != 1:
                    continue
                hospital_col = candidates[0]

                # Group NON-HEADER cells by row (data cells only)
                rows = {}
                for cell in table.cells:
                    if cell.header:
                        continue
                    if cell.row not in rows:
                        rows[cell.row] = {}
                    rows[cell.row][cell.col] = cell

                # Data rows are those after the last header row
                data_row_indices = [r for r in rows.keys() if r > last_header_row]

                for row_idx in sorted(data_row_indices):
                    row_cells = rows[row_idx]
                    
                    # Find row header (governorate name) - prefer readable names (Latin script preferred over garbled Arabic)
                    row_header = None
                    cols_in_row = sorted(row_cells.keys())
                    
                    # Collect all non-numeric candidates with their script quality scores
                    name_candidates = []
                    for col_idx in cols_in_row:
                        cell = row_cells[col_idx]
                        if cell.text and parse_numeric_value(cell.text) is None:
                            text = cell.text.strip()
                            if not text:
                                continue
                            arabic_chars = sum(1 for c in text if '\u0600' <= c <= '\u06FF')
                            latin_chars = sum(1 for c in text if 'A' <= c <= 'Z' or 'a' <= c <= 'z')
                            total_chars = len(text)
                            # Score: prefer Latin script, then clean Arabic (high Arabic ratio), avoid garbled mix
                            if latin_chars > 0 and latin_chars / total_chars > 0.5:
                                score = 100 + latin_chars  # High priority for readable Latin
                            elif arabic_chars > 0 and arabic_chars / total_chars > 0.7:
                                score = 50 + arabic_chars  # Medium priority for clean Arabic
                            else:
                                score = arabic_chars + latin_chars  # Low priority for garbled
                            name_candidates.append((score, col_idx, text))
                    
                    # Sort by score descending, prefer leftmost for ties (English names typically leftmost)
                    name_candidates.sort(key=lambda x: (-x[0], x[1]))
                    
                    if name_candidates:
                        row_header = name_candidates[0][2]
                    
                    # Final fallback: any non-numeric text
                    if row_header is None:
                        for col_idx in reversed(cols_in_row):
                            cell = row_cells[col_idx]
                            if cell.text and parse_numeric_value(cell.text) is None:
                                row_header = cell.text
                                break
                    
                    # Normalize governorate name for Egyptian tables
                    if row_header and context.get("iso3") == "EGY":
                        row_header = normalize_egypt_governorate_name(row_header)
                    
                    # Detect total rows (national totals) - they should have empty area
                    is_total_row = False
                    if row_header:
                        row_header_lower = row_header.lower()
                        total_indicators = ["total", "الإجمالي", "sum", "مجموع", "grand total", "الإجمالى"]
                        if any(indicator in row_header_lower for indicator in total_indicators):
                            is_total_row = True
                            # For national totals, area should be empty
                            row_header = ""
                    
                    # Extract hospital count from hospital column
                    if hospital_col is not None and hospital_col in row_cells:
                        cell = row_cells[hospital_col]
                        col_header = col_headers.get(hospital_col, "hospitals")
                        
                        # Use empty area for national totals
                        context["area"] = "" if is_total_row else (row_header or "")
                        context["indicator"] = col_header
                        
                        candidate = create_extraction_candidate(table, cell, row_header, col_header, context)
                        all_candidates.append(candidate)

            if len(all_candidates) == start:
                all_candidates.extend(self._line_candidates(ocr_result, context))
            if len(all_candidates) == start:
                empty_pages.append(str(ocr_result.page))

        return all_candidates, empty_pages

    @staticmethod
    def finalize(all_candidates, empty_pages):
        from .ocr_layout import consolidate, reconcile

        validated = validate_hospital_statistics(all_candidates)
        validated = list(consolidate(validated))
        reconcile(validated)
        if empty_pages and validated:
            validated[0].warnings.append(
                "No hospital candidates on pages: " + ", ".join(empty_pages)
            )
        return validated

    def _line_candidates(self, result, context):
        """Reuse the winning OCR lines for narrow tables. Never rerun recognition."""
        from .hospital_extract import text_cells, period

        text = "\n".join(line.text for line in result.lines)
        for item in text_cells(
            result.page,
            "ocr",
            text,
            self.check_fn,
            context.get("column"),
            context.get("width"),
        ):
            line = result.lines[item["row"] - 1]
            matches = [w for w in line.words if w.text == item["raw"]]
            token = matches[0] if len(matches) == 1 else line
            cell = TableCell(
                item["row"],
                item["column"],
                item["raw"],
                item["raw"],
                bbox=token.bbox,
                confidence=token.confidence,
            )
            info = dict(
                context,
                area=item["area"],
                indicator=item["header"],
                table_id=item["table"],
            )
            if item["raw_year"]:
                info["year"] = period(
                    item["raw_year"], context.get("calendar", "gregorian")
                )
            candidate = create_extraction_candidate(
                Table([]), cell, item["area"], item["header"], info
            )
            candidate.document_year = item["raw_year"]
            yield candidate


# Convenience function for backwards compatibility
def extract_hospital_evidence(
    pdf_path: Path,
    iso3: str,
    source_url: str,
    pages: Optional[List[int]] = None,
    languages: str = "eng+ara",
    dpi: int = 300,
) -> List[Dict]:
    """Extract hospital evidence from PDF with full provenance."""
    engine = OCREngine(default_dpi=dpi, languages=languages)
    context = {
        "iso3": iso3,
        "country_name": "",
        "source_url": source_url,
        "publisher": "",
        "sha256": "",
        "year": None,
        "pub_year": None,
        "unit": "count",
        "admin_level": 0,
    }

    candidates = engine.extract_candidates(pdf_path, context, pages)
    return [c.to_dict() for c in candidates]


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:
        pdf_path = Path(sys.argv[1])
        engine = OCREngine(languages="eng+ara")
        context = {"iso3": "EGY", "source_url": "test", "sha256": "test"}
        candidates = engine.extract_candidates(pdf_path, context)
        print(json.dumps([c.to_dict() for c in candidates], ensure_ascii=False, indent=2))