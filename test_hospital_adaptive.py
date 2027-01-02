"""Synthetic drift and persistence faults. No network or OCR model required."""

import concurrent.futures
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from survey_tools.hospital_adaptive import budget
from survey_tools.hospital_patterns import audit, locate, match
from survey_tools.hospital_semantics import Word
from survey_tools.hospital_state import (
    append,
    checkpoint,
    history,
    rollback,
    store,
    trim,
    usage,
)
from survey_tools.hospital_templates import VERIFIED
from survey_tools.hospital_watch import Cache, acquire, review

T = VERIFIED[0]
URL = "https://dosweb.dos.gov.jo/databank/JordanInFigures/Jorinfo_2024.pdf"
CTX = dict(T, url=URL)


def strip(label="Number of hospitals"):
    return [
        Word(text, 200 + 1000 * x, 200 + y * 200, 100, 60, 0.95)
        for y, line in enumerate(
            [
                ["Selected Health Indicators"],
                ["Indicator", "2019", "2020", "2021"],
                [label, "10", "20", "30"],
            ]
        )
        for x, text in enumerate(line)
    ]


class Adaptive(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.log = []
        self.entry = {"iso": "JOR", "name": "test", "urls": [URL]}

    def test_relocated(self):
        rows, _ = match(T, strip(), CTX, 3, 80, 90)
        self.assertEqual(
            [(r["raw"], r["raw_year"]) for r in rows],
            [("10", "2019"), ("20", "2020"), ("30", "2021")],
        )
        self.assertEqual(
            set(rows[0]["changes"]),
            {"header", "page count", "rotation", "design", "reordered", "relocated"},
        )

    def test_incompatible(self):
        for k in [
            "boundary",
            "definition",
            "language",
            "unit",
            "publisher",
            "family",
            "calendar",
            "iso",
            "url",
        ]:
            self.assertFalse(
                match(
                    T, strip(), dict(CTX, **{k: "https://example.org/docs"}), 2, 10, 0
                )[0]
            )
        for text in (
            "Hospital beds",
            "No. of Hospitals per person",
            "Private hospitals",
            "Clinics",
            "Number of hospitals %",
        ):
            self.assertFalse(match(T, strip(text), CTX, 2, 10, 0)[0])

    def test_missing_or_ambiguous(self):
        for n in (0, 1, 2):
            rows = locate(
                [T],
                CTX,
                [(i + 1, 0, strip(), False) for i in range(n)],
                10,
                lambda: None,
                self.log.append,
            )
            self.assertEqual(len(rows), 3 if n == 1 else 0)

    def cache(self, i, fn=lambda: [1], check=lambda: None):
        return checkpoint(self.root, str(i), 1000, fn, self.log.append, check)

    def test_corrupt_and_concurrent(self):
        self.cache(1)
        with store(self.root) as db, db:
            db.execute("UPDATE pages SET data=X'00'")
        self.assertEqual(self.cache(1, lambda: [2]), [2])
        self.assertIn("corrupt", [e["event"] for e in self.log])
        with concurrent.futures.ThreadPoolExecutor(4) as pool:
            self.assertEqual(
                list(pool.map(self.cache, [1, 2, 3, 1])), [[2], [1], [1], [2]]
            )
        self.assertEqual(usage(self.root)["entries"], 3)

    def test_resume_and_disk(self):
        self.cache(1)
        for failure in (TimeoutError(), OSError(28, "disk full"), InterruptedError()):
            with self.assertRaises(type(failure)):
                self.cache(2, Mock(side_effect=failure))
        with self.assertRaises(InterruptedError):
            self.cache(3, check=Mock(side_effect=[None, InterruptedError()]))
        self.assertEqual(usage(self.root)["entries"], 1)
        self.assertEqual(self.cache(1, lambda: self.fail()), [1])
        self.assertEqual(self.cache(2), [1])

    def test_revision(self):
        v = append(self.root, "template", "x", T)
        append(self.root, "template", "x", dict(T, language="French"))
        rollback(self.root, "template", "x", v)
        self.cache(1)
        self.assertEqual(trim(self.root, 0)["entries"], 0)
        self.assertEqual(
            [r["language"] for _, r in history(self.root, "template", "x")],
            ["English", "French", "English"],
        )
        with self.assertRaises(ValueError):
            append(self.root, "template", "x", {})

    def test_budget(self):
        for args in ({"seconds": 0}, {"x": 1}, {"max_mb": -1}, {"timeout": True}):
            with self.assertRaises(ValueError):
                budget(args)

    def test_refresh(self):
        path = self.root / "publications"
        append(path, "review", "test", {"sha": "old", "iso": "JOR"})
        with patch.object(
            Cache, "fetch", side_effect=[ConnectionError(), ValueError("damaged")]
        ):
            result = review(
                self.root,
                dict(self.entry, urls=[URL, URL.replace("2024", "2023")]),
                offline=False,
            )
            self.assertEqual(result["retained"], "old")
            self.assertEqual(len(result["errors"]), 2)
        with acquire(path), self.assertRaises(ValueError):
            review(self.root, self.entry)

    def test_audit(self):
        nat = {
            "value": 50,
            "scope": "national",
            "category": "all",
            "header": "Hospital",
            "unit": "hospitals",
            "iso3": "JOR",
            "year": 2023,
        }
        region = dict(nat, scope="region", area="a", value=30)
        rows = audit([nat, region], regions=["a"], prior=[dict(nat, value=10)])
        self.assertIn("large revision", rows[0]["issues"])
        self.assertIn("national and regional discrepancy", rows[0]["issues"])
        rows = audit(
            [dict(nat, issues=[]), dict(region, year=2022), dict(region, year=2022)]
        )
        self.assertNotIn("national and regional discrepancy", rows[0]["issues"])
        self.assertIn("duplicate or competing observation", rows[1]["issues"])
        self.assertTrue(all(r["review"] == "required" for r in rows))
