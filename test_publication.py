import errno
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from survey_tools.publication import publish


class PublicationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.original = Path(tmp.name, "source")
        self.original.write_bytes(b"data")
        self.target = Path(tmp.name, "نتائج.csv")

    def test_existing(self):
        self.target.write_bytes(b"keep")
        with self.assertRaises(OSError):
            publish(self.original, self.target)
        self.assertEqual(self.target.read_bytes(), b"keep")

    @patch("os.link", side_effect=OSError(errno.ENOTSUP, "unsupported"))
    def test_no_links(self, link):
        publish(self.original, self.target)
        self.assertEqual(self.target.read_bytes(), b"data")

    @unittest.skipIf(os.name == "nt", "Windows uses no-replace rename")
    @patch("os.link", side_effect=OSError(errno.ENOTSUP, "unsupported"))
    def test_disk_full(self, link):
        with patch("os.fsync", side_effect=OSError(errno.ENOSPC, "disk full")), self.assertRaises(OSError):
            publish(self.original, self.target)
        self.assertFalse(self.target.exists())
        self.assertEqual(self.original.read_bytes(), b"data")
