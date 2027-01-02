import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from survey_tools.civic_services import (
    AIR,
    airports,
    bahrain_counts,
    french_schools,
    hk_schools,
)
from survey_tools.coverage_refresh import update
from survey_tools.geo_store import GeoError, safe_url
from survey_tools.place_cards import write_cards
from survey_tools.service_feeds import france


class CivicTests(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.p = self.root / "input"

    def test_untrusted_airport_redirect_and_partial(self):
        self.assertEqual(safe_url(AIR), "davidmegginson.github.io")
        with self.assertRaises(GeoError):
            safe_url(AIR + "?extra=1")
        self.p.write_text(
            "id,type,scheduled_service,iso_country,municipality,iso_region\n1,small_airport,yes,EG,Cairo,EG-C\n"
        )
        with self.assertRaises(ValueError):
            airports(self.p, lambda: None)

    def test_school_categories(self):
        text = "2025/26 All schools 52 Primary school 16 Secondary school 7 Primary cum secondary school 28 Special school 1"
        self.p.write_text(text)
        self.assertEqual(hk_schools(self.p), (2026, [52, 16, 7, 28, 1]))
        for wrong in (
            text.replace("52", "53"),
            text.replace("25/26", "25/28"),
            text + text,
        ):
            self.p.write_text(wrong)
            with self.assertRaises(ValueError):
                hk_schools(self.p)

    def test_france_distinct_and_mixed(self):
        records = [
            {
                "identifiant_de_l_etablissement": "0010001A",
                "type_etablissement": stage,
                "code_region": "84",
                "statut_public_prive": "Public",
            }
            for stage in ("Collège", "Lycée")
        ]
        records.extend(
            dict(records[0], identifiant_de_l_etablissement=f"{i:07}A")
            for i in range(20000, 69999)
        )
        self.p.write_text(json.dumps(records))
        data = france(self.p, True)
        self.assertEqual(data[("84", "Public", "Mixed")], 1)
        rows = []
        french_schools(data, lambda *a: rows.append(a))
        self.assertEqual(rows[0][2], 50000)
        self.assertEqual(rows[2][1], "registry_public_mixed_stage")

    def test_bahrain_duplicate(self):
        rows = [
            {"n": i, "governorate": g, "subtype": "FORTS"}
            for i, g in enumerate(("CAPITAL", "NORTHERN", "SOUTHERN"), 1)
        ]
        self.p.write_text(json.dumps(rows))
        self.assertEqual(sum(bahrain_counts(self.p, "historical-sites").values()), 3)
        self.p.write_text(json.dumps(rows + rows))
        with self.assertRaises(ValueError):
            bahrain_counts(self.p, "historical-sites")

    def test_portable_index(self):
        row = {
            "iso3": "EGY",
            "area": "Alexandria",
            "administrative_level": "governorate",
            "publisher": "</script><img>",
            "value": 0,
            "unit": "count",
            "indicator": "museums",
            "observation_year": None,
            "source_category": "government registry",
            "validation_status": "verified",
        }
        write_cards(self.p, [row, dict(row, value=None)], "2026-12-30")
        html = self.p.read_text(encoding="utf8")
        self.assertNotIn("</script><img>", html)
        places, refs, _, _ = json.loads(
            html.split("partial]=")[1].split(";\nconst el")[0]
        )
        self.assertEqual(len(places), 196)
        self.assertEqual(len(places[-1][-1]), 1)
        self.assertEqual(places[-1][-1][0][1], 0)
        self.assertEqual(refs[0][0], row["publisher"])

    def test_offline_scoped_refresh_preserves_places(self):
        for iso in ("BRN", "EGY", "BTN"):
            result = update(
                self.root,
                self.root / "cache",
                lambda: None,
                country=iso,
                metric="facility_counts",
                offline=True,
            )
            self.assertEqual(result["review"], 0)
        cards = (self.root / result["cards"]).read_text(encoding="utf8")
        for marker in ("Bhutan NSB", "Brunei Muara", "Egypt MOHESR"):
            self.assertIn(marker, cards)
