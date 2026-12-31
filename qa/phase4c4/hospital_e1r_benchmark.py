"""Benchmark for Hospital E1-R new OCR engine. Tests the enhanced OCR mode."""

import json
import sys
import time
from collections import Counter
from pathlib import Path

from survey_tools.capmas_health_2024 import OBSERVATIONS, SOURCE
from survey_tools.hospital_extract import extract_file
from survey_tools.hospital_inputs import fingerprint
from survey_tools.hospital_national import DOCUMENTS, TZA_ROWS, URLS

ALIASES = dict(
    zip(
        (
            "Alsharqia",
            "Kaliobeya",
            "Algharbia",
            "Monoufia",
            "Albuhayra",
            "Bani Sweif",
            "Assuit",
            "Elwady El Geded",
            "South of Sinaa",
            "Luxour",
            "Luxur",
        ),
        (
            "Sharkia",
            "Kalyoubia",
            "Gharbia",
            "Menoufia",
            "Behera",
            "Beni Suef",
            "Asyut",
            "El Wadi El Gidid",
            "South Sinai",
            "Luxor",
            "Luxor",
        ),
    )
)


def name(s):
    s = " ".join(s.strip(" -").split())
    return ALIASES.get(s, s).casefold().replace(" ", "")


def score(expected, observed):
    a, b = Counter(expected), Counter(observed)
    tp = sum((a & b).values())
    return {
        "expected": len(expected),
        "returned": len(observed),
        "matches": tp,
        "precision": tp / len(observed) if observed else None,
        "recall": tp / len(expected),
        "f1": 2 * tp / (len(observed) + len(expected)) if (len(observed) + len(expected)) > 0 else 0,
        "missed": list((a - b).elements()),
        "unexpected": list((b - a).elements()),
    }


def run(root):
    for iso, pages, language in [
        ("TZA", [29], "eng"),
        ("EGY", [30, 96, 97], "eng+ara"),
        ("BDI", [127], "fra"),
        ("STP", [38], "por"),
    ]:
        path = root / (iso + ".pdf")
        sha = fingerprint(path, lambda: None)
        assert sha == DOCUMENTS.get(iso, SOURCE["sha256"])
        url = URLS.get(iso, SOURCE["url"])
        if iso == "EGY":
            ref = [
                (k, name(a), v[k])
                for a, v in OBSERVATIONS["governorates"].items()
                for k in ["government", "private"]
            ] + [("government", "total", 677), ("private", "total", 1153)]
        elif iso == "TZA":
            ref = [
                (name(a), v)
                for a, v in {
                    **TZA_ROWS,
                    "Tanzania": 676,
                    "Tanzania Mainland": 662,
                    "Tanzania Zanzibar": 14,
                }.items()
            ]
        elif iso == "BDI":
            ref = list(
                enumerate([69, 73, 73, 90, 93, 109, 140, 149, 176, 246, 278], 2013)
            )
        else:
            ref = [(y, 2) for y in range(2015, 2023)]

        results = {}
        for mode in ["never", "always", "enhanced"]:
            start = time.monotonic()
            data = list(
                extract_file(
                    path, iso3=iso, source=url, pages=pages, ocr=mode, language=language
                )
            )
            assert all(r["review"] == "required" and r["sha256"] == sha for r in data)

            # Determine which methods to check based on mode
            if mode == "never":
                methods = ["pdf-text"]
            elif mode == "always":
                methods = ["ocr-4", "ocr-6", "ocr-adaptive"]
            elif mode == "enhanced":
                # Enhanced OCR engine returns engine names like "tesseract-psm6", "tesseract-psm4"
                # Also add a combined "enhanced" method that uses the best strategy per page
                methods = ["tesseract-psm6", "tesseract-psm4", "tesseract-psm11", "tesseract-psm12", "enhanced"]
            else:
                methods = []

            for method in methods:
                observed = []
                for x in data:
                    if method == "enhanced":
                        # For combined enhanced, use the best result per page (highest confidence)
                        # The enhanced engine already selects the best per page, so we use all enhanced results
                        if not x["method"].startswith("tesseract-psm"):
                            continue
                    elif x["method"] != method:
                        continue
                    if iso == "EGY":
                        observed.append(
                            (
                                "government" if x["page"] == 30 else "private",
                                name(x["area"]),
                                x["value"],
                            )
                        )
                    elif iso == "TZA":
                        observed.append((name(x["area"]), x["value"]))
                    elif iso == "STP" or "national" in x["header"].lower():
                        observed.append((x["year"], x["value"]))
                results[method] = score(ref, observed)
            results[mode + "_seconds"] = time.monotonic() - start

        yield {
            "iso3": iso,
            "pages": pages,
            "language": language,
            "sha256": sha,
            "source": url,
            "results": results,
        }


if __name__ == "__main__":
    print(json.dumps(list(run(Path(sys.argv[1]))), ensure_ascii=False, indent=2))