"""Offline tests. No model environment or OCR software required."""

import os
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from survey_tools.document_provider import LocalModels, ProviderError, capabilities, run
from survey_tools.document_worker import grid, verify
from survey_tools.hospital_fusion import reconcile
from survey_tools.hospital_intelligence import back, intelligence, support
from survey_tools.hospital_semantics import Word, box, interpret


def reading(engine="ocr-ppocr", **attrs):
    return dict(
        {
            "raw": "17",
            "confidence": 0.98,
            "warnings": [],
            "cell_box": [100, 50, 200, 98],
            "header": "Hospitals",
            "method": engine,
        },
        **attrs,
    )


class Intelligence(unittest.TestCase):
    def test_merged(self):
        tokens = [
            '<thead><tr><td rowspan="2"></td><td colspan="2"></td></tr><tr><td></td><td></td></tr></thead><tr><td></td>'
        ]
        cells = list(
            grid(
                tokens,
                [
                    [0, 0, 50, 30],
                    [50, 0, 120, 15],
                    [50, 15, 85, 30],
                    [85, 15, 120, 30],
                    [0, 30, 50, 45],
                ],
            )
        )
        self.assertEqual(
            [c[:5] for c in cells],
            [
                [0, 0, 2, 1, True],
                [0, 1, 1, 2, True],
                [1, 1, 1, 1, True],
                [1, 2, 1, 1, True],
                [2, 0, 1, 1, False],
            ],
        )
        r = {"cell_box": [8600, 2000, 8800, 2100]}
        support(r, {"cells": cells}, (100, 100), 0)
        self.assertEqual(r["structure"]["header_rows"], [0])

    def test_inverse(self):
        w = Word("ت", 100, 20, 40, 20, 0.93)
        for i in range(4):
            self.assertEqual(box(back([w], i)), box([w], i))

    def test_conflicts(self):
        for attr, val in [
            ("unit", "beds"),
            ("area", "West"),
            ("raw", "7"),
            ("ownership", ["private"]),
            ("raw_year", "2024"),
        ]:
            a = reading(
                unit="hospitals", area="East", ownership=["public"], raw_year="2023"
            )
            b = dict(a, method="second")
            b[attr] = val
            (r,) = reconcile([a, b])
            self.assertEqual(r["quarantine"], "conflicting readings")
            self.assertFalse(r["agreement"])
            self.assertEqual(len(r["readings"]), 2)

    def test_adjacent_and_agree(self):
        a, b = list(
            reconcile(
                [
                    reading(),
                    reading("second", confidence=90),
                    reading("second", cell_box=[201, 50, 305, 98]),
                ]
            )
        )
        self.assertTrue(a["agreement"])
        self.assertFalse(b["agreement"])
        self.assertNotIn("approved", a)

    def test_chart(self):
        (r,) = reconcile([reading(layout={"chart_signal": True})])
        self.assertIn("chart", r["quarantine"])

    def test_disabled(self):
        with (
            patch.dict(os.environ, {"SURVEY_DOCUMENT_PYTHON": "cmd"}),
            LocalModels(lambda: None) as w,
        ):
            self.assertFalse(capabilities()["worker"])
            with self.assertRaises(ProviderError):
                w.start()
        self.assertFalse(w.directory.exists())

    def test_timeout_cancel(self):
        with self.assertRaises(ProviderError):
            run(
                [sys.executable, "-c", "import time; time.sleep(10)"],
                lambda: None,
                timeout=0,
            )

        def cancel():
            raise InterruptedError("cancel")

        with self.assertRaises(InterruptedError):
            run([sys.executable, "-c", "pass"], cancel)

    def test_integrity(self):
        with (
            TemporaryDirectory() as d,
            patch("survey_tools.document_worker.metadata.distribution") as m,
        ):
            path = Path(d) / "fake"
            path.write_bytes(b"not weights")
            m.return_value.locate_file.return_value = path
            with self.assertRaisesRegex(ValueError, "Unrecognized"):
                verify()

    def test_fallback(self):
        events = []
        with (
            patch(
                "survey_tools.hospital_intelligence.environment",
                return_value={"packs": {}},
            ),
            patch("survey_tools.hospital_intelligence.pdf_length", return_value=1),
            patch(
                "survey_tools.hospital_intelligence.capabilities",
                return_value={"worker": True},
            ),
            patch(
                "survey_tools.hospital_intelligence.infer",
                side_effect=ProviderError("timeout"),
            ),
            patch(
                "survey_tools.hospital_intelligence.discover",
                return_value=[reading("ocr-discovery", area="x")],
            ),
        ):
            (r,) = intelligence("demo", None, "ai_pixels", lambda: None, events.append)
            self.assertEqual(events[-1]["event"], "fallback")
            self.assertIn("timeout", r["warnings"][-1])
            self.assertNotIn("models", r)

    def test_calendar(self):
        tokens = [
            Word(t, x * 2000, y * 300, 400, 110, 0.8)
            for y, row in enumerate(
                [
                    ["الأسرّة", "المستشفيات", "السنة"],
                    ["100", "3", "١٤٢٣"],
                    ["200", "4", "- 1424"],
                ]
            )
            for x, t in enumerate(row)
        ]
        records, _ = interpret(tokens, 1, "ocr-ppocr")
        self.assertEqual([r["raw"] for r in records], ["3", "4"])
        self.assertTrue(all(r["observed_year"] is None for r in records))

    def test_wrapped_statements(self):
        rows = [
            "qui compte en 2017, 51 établissements (dont 21 CHU,",
            "30 EPH et autres), en activité",
            "Le secteur privé avec 33",
            "établissements hospitaliers",
        ]
        words = [
            Word(t, 100 * x, y * 200, 90, 60, 0.8)
            for y, row in enumerate(rows)
            for x, t in enumerate(row.split())
        ]
        records, _ = interpret(words, 1, "pdf-native")
        self.assertEqual(
            {r["raw"]: r["observed_year"] for r in records if r["raw"] in ("30", "33")},
            {"30": 2017, "33": None},
        )
