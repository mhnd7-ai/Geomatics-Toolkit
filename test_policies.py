import unittest
from survey_tools.rules import policy


class Policies(unittest.TestCase):
    def test_malformed(self):
        for key, v in dict(
            extra=3,
            mode="delete",
            approved="true",
            numeric="n",
            transform="run",
            precision=-1,
            near=float("nan"),
            replacements={"a": []},
            stop="approved",
            bounds=[0],
            formats={"a": "sql"},
            ranges={"a": [2, 1]},
            required=None,
            repair=1,
        ).items():
            with self.subTest(key=key), self.assertRaises(ValueError):
                policy({key: v})
        with self.assertRaises(ValueError):
            policy({"ranges": []})

    def test_invalid_recovery_sources(self):
        from survey_tools.recovery import digest, read, checksum
        from tempfile import TemporaryDirectory
        from pathlib import Path
        import json

        with TemporaryDirectory() as name:
            path = Path(name) / "checkpoint"
            with self.assertRaises(ValueError):
                digest(path)
            data = {"schema": 99}
            path.write_text(json.dumps(dict(data=data, digest=checksum(data))))
            with self.assertRaises(ValueError):
                read(path)
            path.write_text("bad")
            with self.assertRaises(ValueError):
                read(path)
        for options in (
            {"vertical": 1},
            {"geometry": "unknown"},
            {"vertical_tolerance": -1},
            {"bounds": [3, 2, 1, 0]},
        ):
            with self.assertRaises(ValueError):
                policy(options)
