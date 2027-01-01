"""Independent label validation. Do not import extraction code or HTTP clients."""

import csv
import json
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).parent / "docs" / "phase4"
D = ROOT / "hospitalE1R731D"


class IndependentCorpus(unittest.TestCase):
    def test_inputs(self):
        blind = json.loads((D / "blind.json").read_bytes())
        old = set()
        for file in ("hospitalE1R73/references.json", "hospitalE1R731B/holdout.json"):
            for r in json.loads((ROOT / file).read_bytes()):
                old.update((r["url"], r["sha256"]))
        for name, (iso, url, digest) in blind.items():
            self.assertEqual(len(iso), 3)
            self.assertRegex(digest, "^[a-f0-9]{64}$")
            if name in {"JPN", "ESP", "IRL", "IND", "AUS", "DEB", "MEX"}:
                self.assertNotIn(url, old)
                self.assertNotIn(digest, old)

    def test_labels(self):
        seen = set()
        conflicts = []
        with (D / "labels.tsv").open(encoding="utf8") as stream:
            rows = list(csv.DictReader(stream, delimiter="\t"))
        for row in rows:
            counts = list(map(int, row["counts"].split()))
            if len(counts) == 3:
                total, a, b = counts if row["file"] == "JPN" else counts[::-1]
                if total != a + b:
                    conflicts.append(row["area"])
            for i, n in enumerate(counts):
                key = (
                    row["file"],
                    row["page"],
                    row["period"],
                    row["area"],
                    row["scope"],
                    i,
                )
                self.assertNotIn(key, seen)
                seen.add(key)
                self.assertGreaterEqual(n, 0)
        self.assertEqual(conflicts, ["Rajasthan"])
        self.assertEqual(
            Counter(k[0] for k in seen),
            {"IND": 110, "ESP": 57, "JPN": 6, "DEB": 10, "IRL": 1, "AUS": 2},
        )

    def test_simulated_publication_revision(self):
        import hashlib
        import tempfile
        from contextlib import contextmanager
        from unittest.mock import patch

        from survey_tools.hospital_state import history, rollback
        from survey_tools.hospital_watch import Cache, review

        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / "revision.csv"

            @contextmanager
            def local(*args, **kwargs):
                yield p, {"sha256": hashlib.sha256(p.read_bytes()).hexdigest()}

            plans = json.loads(
                (ROOT / "hospitalE1R731C/subscriptions.json").read_bytes()
            )
            entry = dict(
                plans[0], name="controlled", urls=[plans[0]["urls"][0][:-3] + "csv"]
            )
            with patch.object(Cache, "fetch", local):
                for payload, expected in [
                    ("Year,Hospitals\n2021,12", "review required"),
                    ("Year,Hospitals\n2021,12", "unchanged"),
                    ("Year,Hospitals\n2021,14", "review required"),
                    ("Year,Beds\n2021,900", "failed"),
                ]:
                    p.write_text(payload, encoding="utf8")
                    self.assertEqual(review(folder, entry)["state"], expected)
            args = (p.parent / "publications", "review", "controlled")
            revisions = list(history(*args))
            self.assertEqual([r["rows"][0]["value"] for _, r in revisions], [14, 12])
            self.assertEqual(revisions[0][1]["prior_sha"], revisions[1][1]["sha"])
            rollback(*args, revisions[1][0])
            self.assertEqual(
                [r["rows"][0]["value"] for _, r in history(*args)], [12, 14, 12]
            )
            self.assertTrue(
                all(r["rows"][0]["review"] == "required" for _, r in history(*args))
            )
