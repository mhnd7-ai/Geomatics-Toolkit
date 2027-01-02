import csv
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.hospital_audit import audit
from survey_tools.coverage_refresh import selected
from survey_tools.geo_store import safe_url
from survey_tools.hospital_sources import TABLES, brazil, singapore, verify


class HospitalAudit(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_offline_replay(self):
        state = self.root / "state"
        a, b = self.root / "a", self.root / "b"
        first = audit(state, a, True)
        second = audit(state, b, True)
        self.assertEqual((first["covered"], first["missing"]), (100, 95))
        self.assertEqual(sum(first["evidence_counts"].values()), 195)
        # Preserve the exact original 84/111 reference and check every annual value.
        baseline = Path(__file__).parent / "docs/phase4/hospitals827/hospitals.csv"

        def accepted(path):
            with path.open(encoding="utf-8-sig") as f:
                return {
                    r["iso3"]: (r["year"], r["hospitals"])
                    for r in csv.DictReader(f)
                    if r["hospitals"]
                }

        prior = accepted(baseline)
        self.assertEqual((len(prior), 195 - len(prior)), (84, 111))
        phase_a = accepted(
            Path(__file__).parent / "docs/phase4/hospitalA/matrix/hospitals.csv"
        )
        self.assertEqual((len(phase_a), 195 - len(phase_a)), (88, 107))
        phase_b = accepted(
            Path(__file__).parent / "docs/phase4/hospitalB/matrix/hospitals.csv"
        )
        self.assertEqual((len(phase_b), 195 - len(phase_b)), (98, 97))
        self.assertEqual(
            accepted(a / "hospitals.csv"),
            dict(phase_b, BLZ=("2010", "15"), MYS=("2023", "362")),
        )
        self.assertEqual(
            phase_b,
            dict(
                phase_a,
                BDI=("2020", "149"),
                ERI=("2023", "30"),
                FSM=("2011", "5"),
                GNQ=("2017", "18"),
                SOM=("2020", "61"),
                STP=("2022", "2"),
                SYR=("2019", "520"),
                TZA=("2022", "676"),
                YEM=("2024", "277"),
                ZMB=("2021", "212"),
            ),
        )
        self.assertEqual(
            phase_a,
            dict(
                prior,
                CUB=("2022", "150"),
                VUT=("2016", "6"),
                ZWE=("2022", "223"),
                KEN=("2022", "912"),
            ),
        )
        self.assertEqual((second["changed"], second["review"]), (0, 0))
        self.assertTrue(second["failures"])
        self.assertEqual(
            (a / "hospitals.csv").read_bytes(), (b / "hospitals.csv").read_bytes()
        )
        with (a / "hospitals.csv").open(encoding="utf-8-sig") as stream:
            rows = {r["iso3"]: r for r in csv.DictReader(stream)}
        self.assertEqual(len(rows), 195)
        self.assertTrue(all(r["source_url"] for r in rows.values() if r["hospitals"]))
        self.assertEqual(rows["TUV"]["scope"], "international compilation")
        self.assertEqual(rows["IND"]["hospitals"], "")
        with self.assertRaises(FileExistsError):
            audit(state, a, True)

    def test_routes(self):
        for name, (iso, url, _, rows) in TABLES.items():
            self.assertTrue(safe_url(url))
            self.assertTrue(selected(name, iso, "hospitals"))
            self.assertFalse(selected(name, "EGY", "hospitals"))
            self.assertFalse(selected(name, iso, "schools"))
            with self.assertRaises(ValueError):
                verify(name, {y: (0,) for y in rows})

    def test_brazil_controls(self):
        p = self.root / "br"
        text = (
            "segundo tipo (Brasil - junho/2026) Total Atendem a planos privados Total 13 100% Hospital geral 5 100% Hospital especializado 2 100% "
            + "Other 1 100% " * 6
            + "Fonte: CNES/MS - 06/2026."
        )
        p.write_text(text, encoding="utf8")
        self.assertEqual(brazil(p), {2026: (5, 2)})
        for bad in (
            text.replace("13", "14"),
            text + text,
            text.replace("junho", "abril"),
        ):
            p.write_text(bad, encoding="utf8")
            with self.assertRaises(ValueError):
                brazil(p)

    def test_singapore_sector_check(self):
        p = self.root / "sg"
        text = (
            "Hospitals 2023 2024 2025 "
            + "".join(
                label + " 2 2 2 ► Public 1 1 1 ► Not-for-Profit - - - ► Private 1 1 1 "
                for label in (
                    "Acute Hospitals 1",
                    "Psychiatric Hospitals",
                    "Community Hospitals",
                )
            )
            + "Residential Long-Term Care Facilities"
        )
        p.write_text(text, encoding="utf8")
        self.assertEqual(singapore(p)[2025], (2, 2, 2))
        with self.assertRaises(ValueError):
            verify("Singapore hospital series", singapore(p))
        for bad in (
            text.replace("2024", "2023"),
            text.replace("Private 1", "Private 3"),
        ):
            p.write_text(bad, encoding="utf8")
            with self.assertRaises(ValueError):
                singapore(p)
