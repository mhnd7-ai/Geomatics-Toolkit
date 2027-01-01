"""Whole publication conversion, no page/region selection."""

import subprocess
import sys
import tempfile
from pathlib import Path

from raster_r731b import raster

from survey_tools.ocr_engine import pdf_length

src, dst = map(Path, sys.argv[1:])
with tempfile.TemporaryDirectory() as tmp:
    paths = []
    for p in range(1, pdf_length(src) + 1):
        paths.append(Path(tmp) / f"{p}.pdf")
        raster(src, p, paths[-1])
    subprocess.run(["pdfunite", *paths, dst], check=True)
    assert pdf_length(dst) == pdf_length(src)
    assert not subprocess.check_output(["pdftotext", dst, "-"]).strip()
