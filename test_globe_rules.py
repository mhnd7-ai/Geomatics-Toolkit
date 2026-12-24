import unittest
from survey_tools.globe_rules import partitions, predicate
from survey_tools.geo_store import Cache, GeoError
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch


class RuleTests(unittest.TestCase):
    def test_nested(self):
        rule = predicate(
            [
                "OR",
                ["AND", ["name", "starts", "東京"], ["date", "after", "2020-02-29"]],
                ["x", "<", "-2.01"],
            ]
        )
        self.assertTrue(rule(dict(name="東京駅", date="2024-12-01")))
        self.assertFalse(rule(dict(x="-2.01", date="invalid")))
        self.assertFalse(rule(dict(x="NaN")))
        self.assertTrue(rule(dict(x="-2.01001")))
        self.assertFalse(predicate(["name", "!=", "test"])({}))
        self.assertTrue(predicate(["name", "missing", ""])({}))
        self.assertTrue(predicate(["name", "null", ""])({"name": None}))
        for op, v in [
            ("ends", "رسة"),
            ("contains", "در"),
            ("one of", "مدرسة|بيت"),
            ("=", "مدرسة"),
        ]:
            self.assertTrue(predicate(["a", op, v])({"a": "مدرسة"}))

    def test_errors(self):
        for tree in (
            [],
            ["OR"],
            ["field", "exec", ""],
            ["x", ">", "NaN"],
            ["x", "before", "31/12"],
        ):
            with self.assertRaises(ValueError):
                predicate(tree)

    def test_group_path(self):
        rows = [
            dict(iso="XYZ", provider="local", level="2", version="1", id=x)
            for x in ["../../", "東京", "مصر"]
        ]
        self.assertEqual(len(partitions(rows, 1)), 1)
        self.assertEqual(len(partitions(rows, 3)), 3)
        self.assertEqual(partitions(rows, 3), partitions(rows[::-1], 3))
        for name in partitions(rows, 3):
            self.assertRegex(name, r"^region-[a-f0-9]{20}$")

    def test_pins(self):
        with TemporaryDirectory() as root:
            c = Cache(Path(root), max_mb=1, refresh=True)

            def download(url, p, *a, **k):
                p.write_bytes(b"X" * 600000)
                return {"bytes": 600000}

            with (
                patch("survey_tools.geo_store.transfer", download),
                patch("survey_tools.geo_store.validate_file"),
            ):
                url = "https://www.geoboundaries.org/1"
                with c.fetch(url, "json", lambda: None) as (_, info):
                    key = info["key"]
                c.pin(key, "جبال", lambda: None)
                with self.assertRaises(GeoError):
                    c.manage(lambda: None, key)
                with self.assertRaises(GeoError):
                    with c.fetch(url + "2", "json", lambda: None):
                        pass
                with c.fetch(url, "json", lambda: None) as (_, item):
                    self.assertEqual(item["collection"], "جبال")
                c.pin(key, "", lambda: None)
                c.manage(lambda: None, key)
                self.assertFalse(c.keys())

    def test_category_partitions(self):
        rows = [{"id": "001"}]
        self.assertEqual(
            partitions(rows, 4, ["roads", "roads", "ports"]),
            {"category-roads": rows, "category-ports": rows},
        )
        with self.assertRaises(GeoError):
            partitions(rows, 4, ["../../schools"])
