"""Optional QA, Pillow only to turn a real publisher page into an image-only PDF."""

import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from hospital_c_validation import name, score
from PIL import Image

from survey_tools.health_validation import run_tool
from survey_tools.hospital_extract import extract_file
from survey_tools.hospital_inputs import fingerprint
from survey_tools.hospital_national import DOCUMENTS, TZA_ROWS, URLS


def scan(source):
    assert fingerprint(source, lambda: None) == DOCUMENTS["TZA"]
    with TemporaryDirectory() as tmp:
        prefix = Path(tmp) / "page"
        run_tool(
            "pdftoppm",
            "-f",
            "29",
            "-l",
            "29",
            "-singlefile",
            "-scale-to",
            "2800",
            "-png",
            str(source),
            str(prefix),
        )
        pdf = prefix.with_suffix(".pdf")
        with Image.open(prefix.with_suffix(".png")) as image:
            image.convert("RGB").save(pdf, "PDF", resolution=200, quality=97)
        assert not run_tool("pdftotext", str(pdf), "-").strip()
        result = {}
        expected = [
            (name(k), v)
            for k, v in {
                **TZA_ROWS,
                "Tanzania": 676,
                "Tanzania Mainland": 662,
                "Tanzania Zanzibar": 14,
            }.items()
        ]
        for mode, settings in [
            ("automatic", {}),
            ("reviewer_column_4_of_4", {"column": 3, "width": 4}),
        ]:
            found = list(
                extract_file(pdf, iso3="TZA", year=2022, source=URLS["TZA"], **settings)
            )
            assert all(
                x["method"].startswith("ocr") and x["review"] == "required"
                for x in found
            )
            result[mode] = {
                k: score(
                    expected,
                    [(name(x["area"]), x["value"]) for x in found if x["method"] == k],
                )
                for k in ("ocr-4", "ocr-6", "ocr-adaptive")
            }
        return result


if __name__ == "__main__":
    print(json.dumps(scan(Path(sys.argv[1]).absolute()), indent=2))
