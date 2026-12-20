import csv
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from compare_surveys import compare_surveys
from scripts.workflow import load_workflow, run_workflow, save_workflow

ROOT = Path(__file__).resolve().parent
EXAMPLE = ROOT / "examples" / "repeat_survey.json"


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.doc = load_workflow(EXAMPLE)
        self.compare, self.export = self.doc["steps"]
        self.old, self.new = [Path(shutil.copy(EXAMPLE.parent / self.compare["params"][key], self.root))
                              for key in ("reference", "observed")]
        self.report = self.root / self.export["params"]["destination"]

    def snapshot(self):
        return {p.name: p.read_bytes() for p in self.root.iterdir()}

    def test_unordered_replay(self):
        for source in (self.old,self.new):
            header,*rows=source.read_text().splitlines()
            source.write_text("\n".join([header,*reversed(rows)])+"\n")
        second=deepcopy(self.export)
        second["id"]="another"
        second["params"]["destination"]="second.csv"
        self.doc["steps"].append(second)
        self.assertEqual(run_workflow(self.doc,self.root)[2].counts,{"written":4})
        expected=self.root/"expected.csv"
        compare_surveys(self.old,self.new,expected,.03,.02)
        self.assertEqual(self.report.read_bytes(),expected.read_bytes())
        self.assertEqual((self.root/"second.csv").read_bytes(),expected.read_bytes())

    def test_cli_status(self):
        from scripts.workflow import main
        path=self.root/"job.json"
        save_workflow(self.doc,path)
        with patch("sys.argv",["workflow",str(path)]),patch("builtins.print"),patch("sys.stderr"):
            self.assertEqual(main(),0)
            with self.assertRaises(SystemExit):
                main()

    def test_round_trip_and_cli(self):
        saved = self.root / "مقارنة.json"
        save_workflow(self.doc, saved)
        self.assertEqual(load_workflow(saved), self.doc)
        command = [sys.executable, "-m", "scripts.workflow", str(saved)]
        process = subprocess.run(command, cwd=ROOT, check=True, capture_output=True)
        comparison, report = json.loads(process.stdout)
        self.assertEqual([comparison["id"], report["id"]], ["revisit", "report"])
        self.assertEqual(comparison["counts"], dict(within=1, review=1, missing=1, new=1))
        self.assertEqual(report["counts"], {"written": 4})
        self.assertGreaterEqual(comparison["duration_s"], 0)
        reference = self.root / "expected.csv"
        compare_surveys(self.old, self.new, reference, .03, .02)
        self.assertEqual(self.report.read_bytes(), reference.read_bytes())
        with self.report.open(newline="") as stream:
            self.assertEqual([r[:2] for r in list(csv.reader(stream))[1:]],
                             [["101", "within"], ["102", "review"], ["103", "missing"], ["104", "new"]])
        copy = self.root / "copy.json"
        save_workflow(self.doc, copy)
        self.assertEqual(load_workflow(copy), self.doc)
        before = self.snapshot()
        self.assertEqual(subprocess.run(command, cwd=ROOT, capture_output=True).returncode, 2)
        with self.assertRaises(FileExistsError):
            save_workflow(self.doc, saved)
        self.assertEqual(self.snapshot(), before)

    def test_both_limits_inclusive(self):
        header = "point_number,easting,northing,elevation\n"
        self.old.write_text(header + "1,700000,0,2\n2,700000,0,2\n")
        self.new.write_text(header + "1,700000.03,.04,1.98\n2,700000.03,.040001,2\n")
        self.compare["params"]["horizontal_m"] = .05
        results = run_workflow(self.doc, self.root)
        self.assertEqual(results[0].counts, {"within": 1, "review": 1})
        self.assertIn("1,within,0.03,0.04,-0.02,0.05", self.report.read_text())

    def test_preflight_before_any_execution(self):
        before = self.snapshot()
        with patch("scripts.workflow.compare_points") as execute:
            for key, values in {
                "reference": ["missing.csv", "../escape", None, str(self.old)],
                "horizontal_m": [-1, "0.03", True, float("inf"), float("nan")],
                "vertical_m": [None, -0.1],
                "epsg": [4326, 2263, 999999, 0, "32635"],
                "vertical_datum": [" ", None],
            }.items():
                for value in values:
                    with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                        doc = deepcopy(self.doc)
                        doc["steps"][0]["params"][key] = value
                        run_workflow(doc, self.root)
            for extra in [{"operation": "__import__('os')"}, {"id": "report"}, {"params": {}},
                          {"params": {"rows": {"step": "report", "output": "rows"}, "destination": "b.csv"}}]:
                with self.subTest(extra=extra), self.assertRaises(ValueError):
                    last = dict(self.export, id="last", params=dict(self.export["params"], destination="a.csv"))
                    last.update(extra)
                    run_workflow(dict(self.doc, steps=[self.compare, self.export, last]), self.root)
            for doc in (dict(self.doc, version=True), dict(self.doc, version=2),
                        dict(self.doc, steps=[]), dict(self.doc, steps=[self.export, self.compare])):
                with self.assertRaises(ValueError):
                    run_workflow(doc, self.root)
            for rows in ({"step": "revisit", "output": "unknown"}, "revisit.rows"):
                doc = deepcopy(self.doc)
                doc["steps"][1]["params"]["rows"] = rows
                with self.assertRaises(ValueError):
                    run_workflow(doc, self.root)
            for destination in (self.old.name, self.new.name, "../outside.csv", "missing/a.csv", "a.py"):
                self.export["params"]["destination"] = destination
                with self.assertRaises(ValueError):
                    run_workflow(self.doc, self.root)
            execute.assert_not_called()
        self.assertEqual(self.snapshot(), before)

    def test_duplicate_json_keys(self):
        path = self.root / "duplicate.json"
        path.write_text('{"version":2,"version":1}')
        with self.assertRaises(ValueError):
            load_workflow(path)

    def test_cancellation(self):
        for flags, expected in (([True], ["cancelled", "skipped"]), ([False, True], ["success", "cancelled"])):
            before = self.snapshot()
            results = run_workflow(self.doc, self.root, iter(flags).__next__)
            self.assertEqual([r.status for r in results], expected)
            self.assertEqual(self.snapshot(), before)

    def test_invalid_input_skips_only_dependents(self):
        independent = deepcopy(self.compare)
        independent["id"] = "independent"
        self.doc["steps"].append(independent)
        (self.root / "private.csv").write_bytes(self.new.read_bytes() + self.new.read_bytes().splitlines(True)[1])
        self.compare["params"]["observed"] = "private.csv"
        before = self.snapshot()
        results = run_workflow(self.doc, self.root)
        self.assertEqual([r.status for r in results], ["failed", "skipped", "success"])
        self.assertEqual(results[0].error, "Invalid survey data")
        self.assertEqual(self.snapshot(), before)

    def test_partial_write_cleanup(self):
        def fail(stream, rows):
            stream.write("partial")
            raise OSError("private data")

        before = self.snapshot()
        with patch("scripts.workflow.write_report", fail):
            result = run_workflow(self.doc, self.root)[1]
        self.assertEqual(result.status, "failed")
        self.assertNotIn("private", result.error)
        self.assertEqual(self.snapshot(), before)

    def test_concurrent_creator_wins(self):
        def competitor(stream, rows):
            self.report.write_bytes(b"original")

        with patch("scripts.workflow.write_report", competitor):
            result = run_workflow(self.doc, self.root)[1]
        self.assertEqual(result.status, "failed")
        self.assertEqual(self.report.read_bytes(), b"original")
        self.assertEqual(len(self.snapshot()), 3)
