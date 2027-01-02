"""Structural and outage controls without development labels."""

import json
import unittest
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from survey_tools import health_data as health
from survey_tools.hospital_columns import (
    choose_grid,
    hierarchy,
    narrative,
    period,
    validated_rows,
)
from survey_tools.hospital_intelligence import tess
from survey_tools.hospital_semantics import (
    Word,
    date_info,
    indicator,
    metadata_line,
    owners,
    scope,
)


def row(*items):
    return [Word(t, x, 0, 10, 8, 0.9) for x, t in items]


class Semantics(unittest.TestCase):
    def test_negative_units(self):
        for text, kind in [
            ("Hospital admissions", "activity"),
            ("outpatient visits", "activity"),
            ("camas hospitalarias", "beds"),
            ("نسبة المستشفيات", "rate"),
            ("病院 医師", "workers"),
            ("centres de santé", "centres"),
            ("medical establishments", "facilities"),
            ("Arzte im Krankenhaus", "workers"),
            ("clinique", "clinics"),
        ]:
            with self.subTest(text=text):
                self.assertEqual(indicator(text, structured=True), kind)
        self.assertEqual(
            set(owners("private university military hospitals")),
            {"private", "university", "military"},
        )
        self.assertEqual(scope("Subtotal"), "subtotal")
        for t in ["Table 12", "Page 22", "جدول ٤", "Source: 2001", "code 004"]:
            self.assertTrue(metadata_line(t))

    def test_calendar(self):
        self.assertEqual(period("17.08 2018"), "2018")
        self.assertEqual(date_info("١٤٤٣ هـ"), ("hijri", 1443))
        self.assertEqual(date_info("2022/23"), ("fiscal", None))
        for d in ["2020/25", "2024-2021", "2023 AH", "1442"]:
            self.assertEqual(date_info(d), ("ambiguous", None))

    def test_bands(self):
        rows = [
            row((100, "Hospitals")),
            row((70, "Private"), (150, "Public")),
            row((50, "2018"), (90, "2019"), (130, "2018"), (170, "2019")),
            row((0, "Delta"), (50, "15"), (130, "13"), (170, "12")),
        ]
        r, prior = hierarchy(rows, 1, "test")
        self.assertEqual(
            [(i["raw"], i["raw_year"], i["ownership"]) for i in r],
            [
                ("15", "2018", ["private"]),
                ("13", "2018", ["government"]),
                ("12", "2019", ["government"]),
            ],
        )
        more = [row((100, "تابع")), row((90, "١٥"), (260, "شمال"))]
        self.assertEqual(hierarchy(more, 2, "test", prior)[0][0]["area"], "شمال")
        self.assertFalse(hierarchy(more, 3, "test", prior)[0])
        self.assertFalse(hierarchy(more[1:], 2, "test", prior)[0])
        rows[0] = row((100, "Hospital beds"))
        self.assertFalse(hierarchy(rows, 1, "test")[0])

    def test_series_repeats(self):
        seen = {}
        log = []
        a = [
            {
                "rule": "facility type by year",
                "scope": "national",
                "page": 1,
                "raw_year": y,
                "raw": v,
                "header": "hospitals",
                "unit": "hospitals",
            }
            for y, v in [("2010", "76"), ("2011", "70")]
        ]
        b = [dict(x, scope="unknown", page=3) for x in a]
        self.assertEqual(list(validated_rows(a, seen, log.append)), a)
        self.assertEqual(list(validated_rows(b[:1], seen, log.append)), b[:1])
        self.assertFalse(list(validated_rows(b, seen, log.append)))
        self.assertEqual([e["evidence"] for e in log], b)
        self.assertEqual(
            len(
                list(
                    validated_rows([dict(x, area="Delta") for x in b], seen, log.append)
                )
            ),
            2,
        )

    def test_axis(self):
        rows = [
            {"rule": "column", "area": a}
            for a in ("Web report |", "1-lowest|", "2.3 million |", "Upper West")
        ]
        self.assertEqual(list(validated_rows(rows, {}, lambda _: None)), rows[-1:])

    def test_context(self):
        rows = [
            row((0, "In 2018-19 there were 40 public hospitals in Arcadia")),
            row((0, "In 2019-20 there were 4 private hospitals")),
        ]

        def parsed():
            return list(
                narrative([row(*enumerate(r[0].text.split())) for r in rows], 1, "test")
            )

        self.assertEqual(parsed()[-1]["area"], "Arcadia")
        rows.insert(1, row((0, "In another province")))
        self.assertFalse(parsed()[-1]["area"])

    def test_confidence(self):
        token = SimpleNamespace(
            text="22",
            confidence=0.84,
            bbox=SimpleNamespace(x=1, y=2, width=2, height=3),
        )
        with (
            patch("survey_tools.hospital_intelligence.run"),
            patch(
                "survey_tools.hospital_intelligence.parse_tsv",
                return_value=(None, [token]),
            ),
        ):
            self.assertEqual(
                tess("page", "eng", (100, 100), lambda: None)[0].confidence, 0.84
            )

    def test_votes(self):
        def batch(year, confidence):
            return [
                {
                    "header": "Hospitals",
                    "area": "Delta",
                    "row": 90,
                    "column": 7,
                    "raw": "12",
                    "raw_year": str(year),
                    "period_text": str(year),
                    "observed_year": year,
                    "detected_calendar": "gregorian",
                    "calendar_explicit": True,
                    "confidence": confidence,
                    "name_confidence": 0.9,
                    "warnings": [],
                }
            ]

        candidates = [batch(2010, 0.9), batch(2011, 0.8)]
        self.assertIn("quarantine", choose_grid(candidates, lambda _: None)[0])
        candidates.append(batch(2011, 0.82))
        self.assertEqual(
            choose_grid(candidates, lambda _: None)[0]["observed_year"], 2011
        )
        self.assertEqual(candidates[0][0]["observed_year"], 2010)


class Recovery(unittest.TestCase):
    def test_malaysia(self):
        with TemporaryDirectory() as folder:
            f = Path(folder) / "input"

            def data(n):
                return [
                    {
                        "district": "All",
                        "type": "all",
                        "date": "2020-01-01",
                        "state": s,
                        "beds": 1 if s != "Malaysia" else n,
                    }
                    for s in [*health.STATES, "Malaysia"]
                ]

            class Cache:
                @contextmanager
                def fetch(self, url, kind, check, validate):
                    if url == health.MOH or url == health.DOSM:
                        raise health.NetworkError("outage")
                    if url == health.MY_CATALOGUE:
                        f.write_text('"' + health.MY_PARQUET + '?impostor"')
                    elif url == health.MY_PARQUET:
                        f.write_bytes(b"PAR1broken")
                    else:
                        f.write_text(json.dumps(data(16)))
                    validate(f)
                    yield f, {"cache": "verified_fallback", "stale": True}

            result = health.malaysia(Cache(), 2020, 1, lambda: None)
            self.assertEqual(len(result["rows"]), 16)
            evidence = result["rows"][0]["evidence"]
            self.assertEqual(evidence["freshness"], "stale")
            self.assertEqual(evidence["url"], health.MY_API)
            self.assertFalse(evidence["discovered"])
            with self.assertRaises(health.GeoError):
                health.malaysia(Cache(), 2019, 1, lambda: None)
            for invalid in (data(17), data(16)[1:], data(16) * 2):
                f.write_text(json.dumps(invalid))
                with self.assertRaises(ValueError):
                    health.malaysia_beds(f, True, lambda: None)


class IsolatedLabels(unittest.TestCase):
    def test_disputed_name_requires_two_supported_reads(self):
        from survey_tools.hospital_columns import refine_labels

        def result(first, second):
            options = [
                {
                    "area": name,
                    "area_box": [2000, 3400, 3100, 3500],
                    "grid_profile": [1000, i],
                }
                for i, name in enumerate(("Blue", "Glue"))
            ]
            rows = [
                {
                    "row_evidence": options,
                    "area": "Glue",
                    "page": 3,
                    "name_confidence": 0.4,
                    "selection_reason": "grid",
                }
            ]
            with (
                TemporaryDirectory() as folder,
                patch(
                    "survey_tools.hospital_intelligence.tess",
                    side_effect=[row((0, first)), row((0, second))],
                ),
            ):
                return refine_labels(
                    rows,
                    (bytes(1000000), 1000, 1000),
                    Path(folder) / "test",
                    lambda: None,
                    lambda _: None,
                )[0]

        self.assertEqual(result("Blue", "Glue")["area"], "Glue")
        self.assertEqual(result("New", "New")["area"], "Glue")
        self.assertEqual(result("Blue", "Blue")["area"], "Blue")
