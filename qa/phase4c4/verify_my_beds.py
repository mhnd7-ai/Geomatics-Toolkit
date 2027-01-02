"""Offline edition verification. PyArrow is QA only. No implicit pin updates."""

import csv
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

import pyarrow.parquet as pq

from survey_tools.health_data import malaysia_beds


def project(csv_path, parquet_path):
    with csv_path.open(encoding="utf-8-sig") as f:
        src = csv.DictReader(f)
        assert src.fieldnames == ["date", "state", "district", "type", "beds"]
        rows = Counter(tuple(r.values()) for r in src)
    table = pq.read_table(parquet_path)
    assert table.column_names == src.fieldnames
    assert rows and rows == Counter(
        tuple(map(str, row.values())) for row in table.to_pylist()
    )
    series = malaysia_beds(csv_path, False, lambda: None)
    return {
        "rows": table.num_rows,
        "csv": hashlib.sha256(csv_path.read_bytes()).hexdigest(),
        "parquet": hashlib.sha256(parquet_path.read_bytes()).hexdigest(),
        "series": series,
    }


if __name__ == "__main__":
    report = project(*map(Path, sys.argv[1:]))
    from survey_tools.malaysia_edition import DIGEST, projection

    assert report["parquet"] == DIGEST and projection() == report.pop("series")
    print(json.dumps(report))
