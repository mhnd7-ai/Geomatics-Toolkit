"""Phase 3C output and recovery contracts."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from survey_tools.batch import run_batch
from survey_tools.workflow import Operation


class OutputTests(unittest.TestCase):
    def test_log_name_is_reserved_before_any_execution(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            work = root / "work.json"
            handler = Mock(return_value=({}, {}))
            registry = {"publish": Operation(handler, {"destination": "directory"}, ())}
            for name in ["workflow-report.json", "WORKFLOW-report.JSON"]:
                work.write_text(
                    json.dumps(
                        dict(
                            version=1,
                            steps=[
                                dict(
                                    id="first",
                                    operation="publish",
                                    params=dict(destination="safe"),
                                ),
                                dict(
                                    id="last",
                                    operation="publish",
                                    params=dict(destination=name),
                                ),
                            ],
                        )
                    )
                )
                with self.assertRaisesRegex(ValueError, "Duplicate output"):
                    run_batch(work, root, registry=registry)
                handler.assert_not_called()
            self.assertEqual(list(root.iterdir()), [work])


class FieldControls(unittest.TestCase):
    def test_applied_bowditch_corrections(self):
        from survey_tools.traverse import adjust_traverse

        # Grid vectors N100, E101, S100, W100 have +1 m easting error.
        lengths = (100, 101, 100, 100)
        legs = [(n, 90, d) for n, d in zip("ABCD", lengths)]
        adjusted, angular, east, north, perimeter = adjust_traverse(0, 0, 0, legs)
        self.assertEqual((angular, perimeter), (0, 401))
        self.assertAlmostEqual(east, 1)
        self.assertAlmostEqual(north, 0)
        for length, (_, _, record) in zip(lengths, adjusted):
            self.assertAlmostEqual(record[5], -length / 401)
            self.assertAlmostEqual(record[6], 0)
        self.assertAlmostEqual(adjusted[1][1][0], 101 - 201 / 401)
        self.assertEqual(adjusted[-1][1], (0, 0))

    def test_resection_from_constructed_directions(self):
        from survey_tools.resection import solve

        # North, east, southwest observed from (40, 60) with a 12° orientation.
        obs = [(40, 80, 348), (90, 60, 78), (30, 50, 213)]
        xy, angle, *_ = solve(obs, lambda en, ar: en)
        for actual, expected in zip((*xy, angle), (40, 60, 12)):
            self.assertAlmostEqual(actual, expected, places=7)
