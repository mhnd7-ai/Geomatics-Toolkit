"""Run on successive official Jorinfo_{YYYY}.pdf documents, in edition order."""

import hashlib
import json
import sys
import time
from pathlib import Path

from survey_tools.hospital_discovery import inventory
from survey_tools.hospital_patterns import learn, locate
from survey_tools.hospital_templates import VERIFIED
from survey_tools.ocr_engine import pdf_length


def check(paths):
    (template,) = VERIFIED
    for i, path in enumerate(paths):
        start = time.monotonic()
        sha = hashlib.sha256(path.read_bytes()).hexdigest()
        url = "https://dosweb.dos.gov.jo/databank/JordanInFigures/" + path.name
        pages = pdf_length(path)
        if not i:
            training = template["verification"]
            assert sha == training["sha256"]
            p = training["page"]
            _, rot, words, _ = next(inventory(path, p, p, False))
            assert (
                learn(
                    words,
                    url=url,
                    sha=sha,
                    page=p,
                    pages=pages,
                    rotation=rot,
                    reviewer=training["reviewer"],
                    **{
                        k: template[k]
                        for k in (
                            "iso",
                            "publisher",
                            "family",
                            "language",
                            "title",
                            "aliases",
                            "definition",
                            "boundary",
                        )
                    },
                )
                == template
            )
        inputs = (
            row
            for j in range(1, pages + 1, 16)
            for row in inventory(path, j, min(pages, j + 15), False)
        )
        events = []
        rows = locate(
            VERIFIED,
            dict(template, url=url),
            inputs,
            pages,
            lambda: None,
            events.append,
        )
        print(
            json.dumps(
                {
                    "url": url,
                    "sha256": sha,
                    "training": not i,
                    "pages": pages,
                    "seconds": round(time.monotonic() - start, 3),
                    "rows": rows,
                    "events": events,
                }
            )
        )


if __name__ == "__main__":
    check(list(map(Path, sys.argv[1:])))
