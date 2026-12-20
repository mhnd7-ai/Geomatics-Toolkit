"""Fault injection and preflight without desktop dependencies."""

import errno
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from survey_tools.workflow import (
    Paths,
    _parameter,
    _new_file,
    Cancelled,
    parse_workflow,
)
from survey_tools.batch import run_batch


class Resilience(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        # Match run_workflow and run_batch when Windows uses a short TEMP alias.
        self.root = Path(tmp.name).resolve()
        self.target = self.root / "مدارس.csv"

    def test_settings(self):
        def validate(kind, value):
            return _parameter(kind, value, Paths(self.root, self.root), {}, set(), None)

        (self.root / "logo.png").touch()
        valid = dict(type="quality", language="ar", summary=True, logo="logo.png")
        self.assertEqual(
            validate("layer_report_options", valid)["logo"], self.root / "logo.png"
        )
        atlas = dict(
            title="A",
            language="en",
            dpi=120,
            color="#f08320",
            labels=True,
            scale=5000,
            margin=10,
        )
        self.assertEqual(validate("atlas_options", atlas), atlas)
        for change in [
            dict(dpi=601),
            dict(color="#hhh"),
            dict(filter=0),
            dict(language=""),
            dict(margin=-1),
            dict(scale=True),
        ]:
            with self.assertRaises(ValueError):
                validate("atlas_options", atlas | change)
        for change in [dict(logo="../logo.png"), dict(summary=1), dict(type="fake")]:
            with self.assertRaises(ValueError):
                validate("layer_report_options", valid | change)
        with self.assertRaises(ValueError):
            parse_workflow("[" * 3000 + "]" * 3000)

    def test_write_failures(self):
        for code in [errno.EROFS, errno.ENOSPC, errno.EACCES]:
            with (
                patch(
                    "survey_tools.workflow.publish",
                    side_effect=OSError(code, "controlled fault"),
                ),
                self.assertRaises(OSError),
            ):
                with _new_file(self.target) as stream:
                    stream.write("data")
            self.assertFalse(list(self.root.iterdir()))
        with self.assertRaises((OSError, ValueError)):
            with _new_file(self.root / ("x" * 8192)) as stream:
                stream.write("test")
        self.assertFalse(list(self.root.iterdir()))

    def test_death_before_publication(self):
        proc = subprocess.run(
            [
                sys.executable,
                "-c",
                "from survey_tools.workflow import _new_file; import os,sys; from pathlib import Path\n"
                "with _new_file(Path(sys.argv[1])) as f:\n f.write('unfinished'); f.flush(); os._exit(23)",
                str(self.target),
            ],
            timeout=30,
        )
        self.assertEqual(proc.returncode, 23)
        self.assertFalse(self.target.exists())

    def test_repeat_cancel(self):
        for i in range(15):
            out = self.root / str(i)
            out.mkdir()
            result = run_batch(
                "examples/repeat_survey.json", out, cancelled=lambda: True
            )
            self.assertEqual(result["summary"]["cancelled"], 1)
            self.assertFalse((out / "repeat_report.csv").exists())

    @unittest.skipIf(os.name == "nt", "Windows uses no-clobber rename")
    def test_interrupted_exclusive_copy(self):
        with (
            patch("os.link", side_effect=OSError(errno.EXDEV, "no links")),
            self.assertRaises(Cancelled),
        ):
            with _new_file(
                self.target,
                check=unittest.mock.Mock(side_effect=[None, None, Cancelled()]),
            ) as f:
                f.write("test")
        self.assertFalse(list(self.root.iterdir()))
