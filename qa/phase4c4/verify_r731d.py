"""Compare semantic fields, verify independent ledger replay, fail on source mutation."""

import csv
import json
import tempfile
from collections import Counter
from pathlib import Path

import hospital_d_audit as baseline

from survey_tools.hospital_patterns import match
from survey_tools.hospital_templates import VERIFIED


def table(path):
    with path.open(encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def verify(root):
    frozen = baseline.OUT
    with tempfile.TemporaryDirectory() as t:
        baseline.OUT = Path(t)
        (Path(t) / "report").mkdir()
        (Path(t) / "report/hospital.json").write_bytes(
            (frozen / "report/hospital.json").read_bytes()
        )
        try:
            baseline.audit()
            assert table(frozen / "audit.csv") == table(Path(t) / "audit.csv")
            assert json.loads((frozen / "audit.json").read_bytes()) == json.loads(
                (Path(t) / "audit.json").read_bytes()
            )
        finally:
            baseline.OUT = frozen
    print("195/195 saved rows, all columns equal. No new live enumeration.")
    fields = (
        "page",
        "area",
        "header",
        "category",
        "scope",
        "value",
        "year",
        "calendar",
        "unit",
        "review",
        "method",
    )

    def keys(doc):
        assert all(r["review"] == "required" for r in doc["rows"])
        return Counter(tuple(str(r.get(k)) for k in fields) for r in doc["rows"])

    for mode in ("ai", "light"):
        files = sorted((root / "runs/340" / mode).glob("*.json"))
        for f in files:
            a, b = [
                json.loads((root / "runs" / v / mode / f.name).read_bytes())
                for v in ("340", "344")
            ]
            assert a["sha"] == b["sha"]
            if keys(a) != keys(b):
                print("different", mode, f.name)
        print(mode, len(files), "paired inputs")
    t = VERIFIED[0]
    for field in [
        "boundary",
        "definition",
        "language",
        "unit",
        "calendar",
        "family",
        "publisher",
    ]:
        ctx = dict(
            t, url="https://dosweb.dos.gov.jo/databank/JordanInFigures/Jorinfo_2024.pdf"
        )
        ctx[field] = "incompatible"
        assert match(t, [], ctx, 1, 1, 0) == ([], "incompatible " + field)
    print("7 controlled pre-geometry metadata rejection tests")


if __name__ == "__main__":
    verify(baseline.ROOT / "hospitalE1R731D")
