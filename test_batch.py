"""Regression checks for the portable engine, with no desktop dependencies."""

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from survey_tools.batch import run_batch
from survey_tools.workflow import (
    OPERATIONS,
    Operation,
    load_workflow,
    parse_workflow,
    save_workflow,
)

EXAMPLES = Path(__file__).parent / "examples"


class BatchTests(unittest.TestCase):
    def test_failed_receipt(self):
        from unittest.mock import patch
        from survey_tools.recovery import Journal
        original=Journal.write
        def write(j):
            if len(j.state["done"])>1:
                raise OSError(28,"simulated")
            original(j)
        with patch.object(Journal,"write",write):
            result=self.batch(files=[self.good],recovery="new")
        self.assertEqual([r["status"] for r in result["files"][0]["steps"]],["success","failed"])
        with self.assertRaises(ValueError):self.batch(files=[self.good],recovery="resume")

    def test_recovery(self):
        def interrupt(index,*args):
            if index==2:raise KeyboardInterrupt()
        with self.assertRaises(KeyboardInterrupt):
            self.batch(files=[self.good,self.bad],recovery="new",progress=interrupt)
        export=self.output/"رفع_repeat_report.csv"
        before=export.stat().st_mtime_ns
        data=self.good.read_bytes()
        self.good.write_bytes(data+b" ")
        with self.assertRaises(ValueError):self.batch(files=[self.good,self.bad],recovery="resume")
        self.good.write_bytes(data)
        result=self.batch(files=[self.good,self.bad],recovery="resume")
        self.assertEqual(result["summary"]["success"],1)
        self.assertEqual(before,export.stat().st_mtime_ns)
        export.write_bytes(b"changed")
        with self.assertRaises(ValueError):self.batch(files=[self.good,self.bad],recovery="resume")
        checkpoint=self.output/"survey-checkpoint.json"
        checkpoint.write_text("{}")
        with self.assertRaises(ValueError):self.batch(files=[self.good,self.bad],recovery="resume")

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.output = self.root / "تقارير"
        self.inputs = self.root / "بيانات"
        self.output.mkdir()
        self.inputs.mkdir()
        self.workflow = self.root / "batch.json"
        self.doc = load_workflow(EXAMPLES / "repeat_survey.json")
        self.doc["steps"][0]["params"]["observed"] = "$input"
        shutil.copy(EXAMPLES / "survey_points.csv", self.root)
        save_workflow(self.doc, self.workflow)
        self.good = self.inputs / "رفع.csv"
        shutil.copy(EXAMPLES / "revisit_points.csv", self.good)
        self.bad = self.inputs / "bad.csv"
        self.bad.write_bytes(b"\xff")
        self.report = self.output / "workflow-report.json"

    def batch(self, **options):
        return run_batch(self.workflow, self.output, **options)

    def test_folder_unicode_continue(self):
        before = self.good.read_bytes()
        progress = []
        result = self.batch(
            folder=self.inputs, progress=lambda *args: progress.append(args)
        )
        self.assertEqual(result, json.loads(self.report.read_text(encoding="utf8")))
        self.assertEqual(
            result["summary"], dict(success=1, failed=1, skipped=0, cancelled=0)
        )
        self.assertEqual(result["files"][0]["steps"][1]["status"], "skipped")
        self.assertTrue((self.output / "رفع_repeat_report.csv").exists())
        self.assertFalse((self.output / "bad_repeat_report.csv").exists())
        self.assertEqual(self.good.read_bytes(), before)
        self.assertEqual([p[0] for p in progress], list(range(5)))
        with self.assertRaises(ValueError):
            self.batch(files=[self.bad])

    def test_stop(self):
        result = self.batch(files=[self.bad, self.good], continue_on_error=False)
        self.assertEqual([f["status"] for f in result["files"]], ["failed", "skipped"])
        self.assertEqual(list(self.output.iterdir()), [self.report])

    def test_cancel_during_write(self):
        writing = False

        def notify(done, total, filename, step):
            nonlocal writing
            writing = "write_csv" in step

        polls = 0

        def stop():
            nonlocal polls
            if writing:
                polls += 1
            return polls == 3

        result = self.batch(
            files=[self.good, self.bad], progress=notify, cancelled=stop
        )
        self.assertEqual(
            [f["status"] for f in result["files"]], ["cancelled", "skipped"]
        )
        self.assertEqual(list(self.output.iterdir()), [self.report])

    def test_invalid_files_and_conflicts(self):
        other = self.root / self.good.name
        other.write_text("untouched")
        for options in (
            {},
            {"files": [self.good, other]},
            {"files": [self.good, self.good]},
            {"files": [self.workflow]},
            {"files": [self.good], "folder": self.inputs},
            {"folder": self.output},
            {"files": [self.root / "missing.csv"]},
        ):
            with self.subTest(options=options), self.assertRaises(ValueError):
                self.batch(**options)
            self.assertFalse(list(self.output.iterdir()))
        with self.assertRaises(ValueError):
            run_batch(EXAMPLES / "repeat_survey.json", self.output, files=[self.good])
        target = self.output / "رفع_repeat_report.csv"
        target.write_text("original")
        with self.assertRaises(ValueError):
            self.batch(folder=self.inputs)
        self.assertEqual(target.read_text(), "original")
        self.assertFalse(self.report.exists())

    def test_concurrent_and_late_conflicts(self):
        def notify(done, total, filename, step):
            if done == 0:
                with self.assertRaises(RuntimeError):
                    self.batch(files=[self.good])
                self.bad.unlink()

        result = self.batch(files=[self.good, self.bad], progress=notify)
        self.assertEqual(result["summary"]["failed"], 1)
        self.assertEqual(
            result["files"][1]["steps"][0]["error"], "Files changed after validation"
        )

    def test_json_limits_and_registration(self):
        for text in (
            "[" * 2000,
            " " * 1_048_577,
            '{"steps":[],"version":1}',
            json.dumps(dict(self.doc, steps=self.doc["steps"] * 129)),
        ):
            with self.assertRaises(ValueError):
                parse_workflow(text)
        doc = dict(
            version=1, steps=[dict(id="registered", operation="extra", params={})]
        )
        registry = dict(
            OPERATIONS, extra=Operation(lambda check: ({}, {"ok": 1}), {}, ())
        )
        path = self.root / "extra.json"
        save_workflow(doc, path, registry=registry)
        with self.assertRaises(ValueError):
            load_workflow(path)
        result = run_batch(path, self.output, registry=registry)
        self.assertEqual(result["files"][0]["steps"][0]["counts"], {"ok": 1})

    def test_symlink_escape(self):
        with tempfile.TemporaryDirectory() as tmp:
            try:
                (self.output / "escape").symlink_to(tmp, target_is_directory=True)
            except OSError:
                self.skipTest("Symlinks unavailable")
            self.doc["steps"][1]["params"]["destination"] = "escape/report.csv"
            self.workflow.write_text(json.dumps(self.doc))
            with self.assertRaises(ValueError):
                self.batch(files=[self.good])
            self.assertFalse(list(Path(tmp).iterdir()))
