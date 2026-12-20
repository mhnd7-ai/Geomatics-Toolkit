import csv
import tempfile
import unittest
from pathlib import Path

from survey_tools.presets import issue_totals


class Stabilization(unittest.TestCase):
    def test_distinct_counts_across_gates(self):
        with tempfile.TemporaryDirectory() as tmp:
            folders = []
            steps = []
            results = []
            for i, rows in enumerate(
                (
                    [("near", "review"), ("normalize", "safe")],
                    [
                        ("near", "review"),
                        ("normalize", "auto"),
                        ("precision", "manual"),
                    ],
                    [("near", "review"), ("invalid_geometry", "review")],
                )
            ):
                folder = Path(tmp) / str(i)
                folder.mkdir()
                folders.append(folder)
                with (folder / "report.csv").open("w", newline="") as f:
                    w = csv.writer(f)
                    w.writerow("category action severity record field original".split())
                    for code, action in rows:
                        w.writerow([code, action, "Warning", 1, "a", 2])
                steps.append(
                    dict(
                        id=str(i),
                        operation="clean" if i == 1 else "inspect_data",
                        params=dict(
                            layer=dict(step=str(i - 1)),
                            destination=str(i),
                            options=dict(mode="safe"),
                        ),
                    )
                )
                results.append(dict(status="failed" if i == 2 else "success"))
            self.assertEqual(
                issue_totals(dict(steps=steps), [dict(steps=results)], folders),
                dict(
                    issues=4,
                    occurrences=7,
                    corrections=2,
                    automatic=1,
                    manual=1,
                    unresolved=2,
                    introduced=1,
                    warnings=2,
                ),
            )
