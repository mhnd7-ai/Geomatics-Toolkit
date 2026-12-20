"""Exercise the actual Excel sheet boundary with an independent reader."""

from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter, process_time
import resource
import sys

sys.path.insert(0, ".")
from survey_tools.excel import workbook
from openpyxl import load_workbook
from zipfile import ZipFile

with TemporaryDirectory() as tmp:
    path = Path(tmp) / "حد.xlsx"
    count = 1048577
    start = perf_counter()
    cpu = process_time()
    with workbook(path, ["id", "z"], rtl=True, sheet="Coordinates") as append:
        for i in range(count):
            append([f"{i:010}", -0.25 if i % 2 else None])
    print(
        "rows, wall s, CPU s, RSS KiB, bytes",
        count,
        perf_counter() - start,
        process_time() - cpu,
        resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        path.stat().st_size,
    )
    with ZipFile(path) as z:
        assert z.testzip() is None
    book = load_workbook(path, read_only=True)
    i = 0
    for name in ("Coordinates", "Coordinates 2"):
        rows = book[name].values
        assert next(rows) == ("id", "z")
        for row in rows:
            assert row == (f"{i:010}", -0.25 if i % 2 else None)
            i += 1
        print("Verified cumulative records", name, i)
    book.close()
    assert i == count
