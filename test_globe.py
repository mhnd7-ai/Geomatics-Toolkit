"""No QGIS or internet required."""

import json
import unittest
from pathlib import Path
from survey_tools.globe import (
    fold,
    rank,
    decode,
    review,
    restore,
    GeoError,
    GROUPS,
    TAGS,
    LABELS,
)
from survey_tools.geo_catalog import filters


class GlobeTests(unittest.TestCase):
    def test_search(self):
        for text in "القَــاهِرة Cairo Français España São München İstanbul 東京 北京 서울 Αθήνα Москва दिल्ली Italia".split():
            self.assertEqual(rank(text, [["xyz"], [fold(text)]]), [1])
        self.assertEqual(fold("إســكَنْدَرِيَّة١۲"), fold("اسكندريه12"))
        self.assertEqual(fold("São Paulo"), fold("sao paulo"))
        self.assertEqual(rank("Riyad", [["riyadh"], ["riyad"], ["riyad"]]), [1, 2, 0])
        self.assertEqual(rank("lodon", [["london"]], True), [0])

    def test_tags(self):
        for _, _, keys in GROUPS:
            for name in keys.split():
                self.assertIn(name, LABELS)
                self.assertIn(TAGS[name], filters(dict(categories=[name])))

    def test_preset(self):
        options = dict(
            source="reference",
            categories=["roads"],
            epsg=6933,
            chunk=256,
            memory_mb=32,
            profile="low",
            offline=True,
            download_mb=256,
            max_mb=1600,
            days=90,
            geometry=0,
            dissolve=False,
            atlas=False,
            operation=0,
            fallback="none",
            year=2020,
            duplicates=False,
            preview=500,
        )
        r = dict(provider="ne", iso="JPN", level="1", version="v", id="東京")
        doc = dict(schema="atlas/1", settings=options, regions=[list(r.values())])
        self.assertEqual(restore(decode(json.dumps(doc)), [r]), [r])
        with self.assertRaises(GeoError):
            restore(doc, [dict(r, version="v2")])
        for bad in [
            dict(chunk=False),
            dict(categories=["../../x"]),
            dict(offline=1),
            dict(url="https://invalid.example"),
            dict(days=0),
            dict(profile="fast"),
        ]:
            with self.assertRaises(GeoError):
                decode(json.dumps(dict(doc, settings=options | bad)))
        for rows in ([r, r], [r, dict(r, version="bad")]):
            with self.assertRaises(GeoError):
                review(rows)

    def test_neutral(self):
        for path in Path("survey_tools").glob("globe*.py"):
            self.assertNotRegex(
                path.read_text(encoding="utf8"),
                r"\b(EGY|Egypt|Alexandria|USA|Japan|Cairo)\b",
            )
