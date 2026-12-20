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
