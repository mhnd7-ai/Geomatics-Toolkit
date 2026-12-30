import csv
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from survey_tools import dynamic_world as dw
from survey_tools.coverage_refresh import selected
from survey_tools.singapore_schools import NATIONAL, national, planning


class Evidence(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)

    def test_reordered_and_masked(self):
        first = {"properties": {"slot": 0, "current": 0, "current_n": 4}}
        second = {"properties": {"slot": 1, "prior": 0.45, "prior_n": 5}}
        data = dw.checked([second, first], 2)
        self.assertEqual(data[0]["current"], 0)
        self.assertIsNone(data[1]["current"])
        for rows in (
            [first],
            [first, first],
            [second, {"properties": {"slot": 0, "current": 1.1, "current_n": 2}}],
        ):
            with self.assertRaises(ValueError):
                dw.checked(rows, 2)

    def test_partial_resume_and_offline(self):
        points = [(29.1, 31.1), (30.2, 32.2), (29.1, 31.1)]
        conn = Mock()
        result = {
            "features": [{"properties": {"slot": 0, "current": 0.7, "current_n": 3}}]
        }

        def run(offline=False):
            return dw.run(points, 2024, self.folder, conn, lambda: None, 1, offline)

        with patch.object(dw, "expression") as query:
            query.return_value.getInfo.return_value = result
            self.assertEqual(run()[1]["skipped"], 1)
            self.assertEqual(run()[1]["cached"], 1)
            self.assertEqual(len(run(True)[0]), 2)
            self.assertEqual(conn.call_count, 2)
            next(self.folder.glob("*.json")).write_text("corrupt")
            self.assertEqual(len(run(True)[0]), 1)
            self.assertEqual(run()[1]["fetched"], 1)
            self.assertEqual(query.call_count, 3)

    def test_provider_failure_bound(self):
        with patch.object(dw, "expression", side_effect=RuntimeError("secret")) as call:
            values, stats = dw.run(
                [(i, 0) for i in range(8)], 2024, self.folder, Mock(), lambda: None, 8
            )
            self.assertFalse(values)
            self.assertEqual(call.call_count, 3)
            self.assertNotIn("secret", str(stats))
            self.assertEqual(stats["skipped"], 5)

    def test_cancel_before_publish(self):
        def stop():
            raise InterruptedError

        with self.assertRaises(InterruptedError):
            dw.run([(1, 1)], 2024, self.folder, Mock(), stop, 1)
        self.assertFalse(list(self.folder.iterdir()))

    def test_reject_inconsistent_schools(self):
        rows = [
            {"DataSeries": k, "2025": str(n)}
            for k, n in zip(
                (
                    "Total",
                    "    Primary Schools",
                    "    Secondary Schools",
                    "    Mixed Level Schools",
                    "    Pre-University",
                ),
                (10, 4, 3, 2, 1),
            )
        ]
        p = self.folder / "schools"
        payload = {
            "success": True,
            "result": {"resource_id": NATIONAL, "records": rows, "total": 5},
        }
        p.write_text(json.dumps(payload))
        self.assertEqual(national(p)[2025]["schools"], 10)
        rows[0]["2025"] = "9"
        p.write_text(json.dumps(payload))
        with self.assertRaises(ValueError):
            national(p)
        with self.assertRaises(ValueError):
            planning(p, 2025, {})

    def test_routing_and_real_aggregates(self):
        self.assertTrue(selected("PSA beds", "PHL", "authorized_beds"))
        self.assertFalse(selected("PSA beds", "PHL", "hospitals"))
        self.assertTrue(selected("SingStat MOE regions", "SGP", "schools"))
        self.assertFalse(selected("SingStat MOE", "PHL", "schools"))
        base = Path(__file__).parent / "docs/phase4/satellite827c"
        with (base / "official.csv").open(encoding="utf-8-sig") as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(len(rows), 84)
        for key, expected in [("schools", 335), ("authorized_beds", 114623)]:
            group = [r for r in rows if r["indicator"] == key]
            self.assertEqual(
                [int(r["value"]) for r in group if not r["area"]], [expected]
            )
            self.assertEqual(sum(int(r["value"]) for r in group if r["area"]), expected)
