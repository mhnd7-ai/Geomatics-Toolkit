"""Hospital D regression tests. All network faults are injected locally."""

import errno
import json
import ssl
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from survey_tools import hospital_engine as h
from survey_tools.hospital_dashboard import export, snapshot
from test_refresh826b import BAHRAIN, check, record, transfer, valid

MATRIX = Path(__file__).resolve().parent / "docs/phase4/hospitalC/matrix"


class HospitalEngine(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.seed, self.regions, self.facets = h.baseline(MATRIX)
        self.old = self.seed["BHR"]
        self.row = dict(
            record(),
            observation_year=2026,
            value=35,
            confidence_evidence=self.old["definition"],
        )
        self.receipt = {"Bahrain NHRA": {"cache": "download", "sha256": "0" * 64}}

    def commit(self, db, rows):
        return h.apply_source(
            db,
            self.seed,
            self.regions,
            [],
            "Bahrain NHRA",
            rows,
            self.receipt,
            [],
            "BHR",
            False,
            check,
        )

    def test_new_edition_and_revision(self):
        with h.session(self.root) as db, db:
            self.assertEqual(self.commit(db, [self.row])["changed"], ["BHR"])
            for change in (
                {"value": 36},
                {"value": None},
                {"observation_year": 2024},
                {"confidence_evidence": "clinics"},
                {"publisher": "other"},
                {"sha256": "a" * 64},
            ):
                self.assertEqual(
                    self.commit(db, [dict(self.row, **change)])["review"], 1
                )
            self.assertEqual(self.commit(db, [self.row, self.row])["review"], 2)
            self.assertEqual(self.commit(db, [])["state"], "failed")
        data = snapshot(self.root, MATRIX)
        self.assertEqual(
            [r["count"] for r in data["history"] if r["iso3"] == "BHR"], [34, 35]
        )
        self.assertTrue(data["review"])

    def test_anomalies(self):
        for value in (0, 100, 35.5, -1):
            self.assertTrue(
                h.anomalies(self.old, dict(self.row, value=value), [], [], [])
            )
        area = dict(self.row, area="A", administrative_level="province", value=35)
        for areas in ([], [area, area], [dict(area, observation_year=2025)]):
            self.assertTrue(h.anomalies(self.old, self.row, areas, [area], []))
        sectors = [
            {"category": x, "value": 15, "year": 2026}
            for x in ("private", "government")
        ]
        self.assertIn(
            "ownership imbalance", h.anomalies(self.old, self.row, [], [], sectors)
        )
        egypt = dict(
            self.row,
            iso3="EGY",
            publisher="CAPMAS hospitals",
            value=1830,
            observation_year=2024,
        )
        parts = [r for r in self.regions if r["iso3"] == "EGY"]
        self.assertIn(
            "regional imbalance",
            h.anomalies(self.seed["EGY"], dict(egypt, value=1800), parts, parts, []),
        )

    def test_rollback_and_competing_process(self):
        program = """import os,sys
from survey_tools.hospital_engine import session
try:
 with session(sys.argv[1]) as db,db:
  db.execute("DELETE FROM editions")
  os._exit(17)
except ValueError as e:
 if "already active" not in str(e):raise
 sys.exit(23)
"""

        def child():
            return subprocess.run(
                [sys.executable, "-c", program, str(self.root)], check=False, timeout=20
            ).returncode

        with h.session(self.root) as db, db:
            self.commit(db, [self.row])
            self.assertEqual(child(), 23)
        self.assertEqual(child(), 17)
        with h.session(self.root) as db:
            self.assertEqual(h.current(db, self.seed)["BHR"]["hospitals"], 35)

    def test_checkpoint_resume(self):
        with (
            patch.object(h, "SOURCES", ("OECD", "WHO Europe HFA_471")),
            patch.object(
                h,
                "inspect_source",
                side_effect=[([], {}, []), InterruptedError, ([], {}, [])],
            ) as inspect,
        ):
            with self.assertRaises(InterruptedError):
                h.refresh(self.root, MATRIX)
            self.assertEqual(
                list(h.refresh(self.root, MATRIX, resume=True)), ["WHO Europe HFA_471"]
            )
            self.assertEqual(inspect.call_count, 3)

    def test_due(self):
        with (
            patch.object(h, "SOURCES", ("Bahrain NHRA",)),
            patch.object(
                h, "inspect_source", return_value=([self.row], self.receipt, [])
            ) as inspect,
        ):
            for _ in range(2):
                h.refresh(
                    self.root,
                    MATRIX,
                    country="BHR",
                    offline=False,
                    due=True,
                    intervals={"Bahrain NHRA": "daily"},
                )
            inspect.assert_called_once()

    def test_network_and_storage_faults(self):
        cases = [
            HTTPError(BAHRAIN, i, "failure", {}, None)
            for i in (403, 404, 429, 500, 502, 503)
        ]
        cases += [
            TimeoutError(),
            ConnectionResetError(),
            URLError(ssl.SSLCertVerificationError()),
            OSError(errno.ENOSPC, "disk full"),
        ]
        for i, fault in enumerate(cases):
            with self.subTest(fault=fault), patch("survey_tools.geo_store.wait"):
                cache = h.Diagnostics(self.root / str(i), True, False, {})
                cache.events = []
                with (
                    patch("survey_tools.geo_store.transfer", transfer),
                    cache.fetch(BAHRAIN, "json", check, validate=valid),
                ):
                    pass
                with patch("survey_tools.geo_store.build_opener") as op:
                    op.return_value.open.side_effect = fault
                    with (
                        self.assertRaises((h.GeoError, OSError)),
                        cache.fetch(BAHRAIN, "json", check, validate=valid),
                    ):
                        pass
                    self.assertIn(op.return_value.open.call_count, (1, 2))
                    if isinstance(fault, HTTPError):
                        self.assertEqual(cache.events[0]["http"], fault.code)
                cache.offline = True
                with cache.fetch(BAHRAIN, "json", check, validate=valid) as (p, _):
                    self.assertEqual(p.read_bytes(), b"[1]")

    def test_offline_and_integrity(self):
        with patch("survey_tools.geo_store.transfer", side_effect=AssertionError):
            self.assertEqual(len(h.refresh(self.root, MATRIX)), len(h.SOURCES))
            data = snapshot(self.root, MATRIX)
        self.assertEqual(len(data["countries"]), 195)
        self.assertEqual(sum(x["hospitals"] is None for x in data["countries"]), 95)
        out = self.root / "report"

        def stop():
            raise InterruptedError

        with self.assertRaises(InterruptedError):
            export(data, out, stop)
        self.assertFalse(out.exists())
        export(data, out)
        with self.assertRaises(FileExistsError):
            export(data, out)
        self.assertEqual(
            len(json.loads((out / "hospital.json").read_bytes())["countries"]), 195
        )
        path = self.root / "hospital_matrix.json"
        path.write_bytes(b"[]")
        with self.assertRaises(ValueError):
            h.baseline(self.root)
        path.write_text("province,عدد المستشفيات,year\n", encoding="utf8")
        self.assertEqual(
            h.suggested_fields(path), {"area": [1], "measure": [2], "year": [3]}
        )

    def test_drift_never_follows_links(self):
        page = self.root / "broken.html"
        page.write_text(
            '<th>District</th><th>Hospitals</th><a href="/health/new.pdf"><a href="https://other.invalid/health"><a href="/health?q=secret">'
        )
        with patch("survey_tools.geo_store.transfer", side_effect=AssertionError):
            hints = h.suggested_fields(page, "https://example.org/stats")
        self.assertEqual(hints["measure"], [2])
        self.assertEqual(
            hints["same_origin_review_only"], ["https://example.org/health/new.pdf"]
        )
