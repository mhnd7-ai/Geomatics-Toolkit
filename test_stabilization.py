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

    def test_recovery_lock_and_expiration(self):
        import json, time
        from survey_tools.recovery import acquire, checksum, read

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with acquire(root):
                with self.assertRaises(ValueError):
                    acquire(root)
            with acquire(root):
                path = root / "state.json"
                for created in (0, int(time.time())):
                    state = dict(
                        attempt=1, engine="1.8.1", schema=1, done={}, created=created
                    )
                    path.write_text(
                        json.dumps(dict(data=state, digest=checksum(state)))
                    )
                    if created:
                        self.assertEqual(read(path), state)
                    else:
                        with self.assertRaises(ValueError):
                            read(path)

    def test_workbook_limits(self):
        from survey_tools.excel import workbook, cell
        from zipfile import ZipFile

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "book.xlsx"
            with workbook(
                path, ["id", "z"], {"a": 1, "b": 2}, True, 2, sheet="Coordinates"
            ) as append:
                append(["000000000000000000001", -5.25])
                append(["=1+1", None])
                append.sheet("Errors", ["Reason"])
                append(["تنبيه"])
            with ZipFile(path) as z:
                self.assertIsNone(z.testzip())
                for sheet in ("Summary 2", "Coordinates 2", "Errors"):
                    self.assertIn(sheet.encode(), z.read("xl/workbook.xml"))
            for value in ("😀" * 16384, "\n" * 254):
                with self.assertRaises(ValueError):
                    cell(value)
