"""Local contention and ordered survey throughput. Run with PYTHONPATH=."""
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter

from survey_tools.geo_store import Cache, GeoError
from survey_tools.recovery import acquire
from survey_tools.survey_records import iter_points

with TemporaryDirectory() as d:
    root = Path(d)
    csv = root/"input.csv"
    with csv.open("w") as out:
        out.write("point_number,easting,northing,elevation\n")
        for i in range(1,100001):
            out.write(f"{i},123.45,678.9,0\n")
    elapsed = []
    for _ in range(3):
        start = perf_counter()
        assert sum(1 for _ in iter_points(csv,ordered=True)) == 100000
        elapsed.append(perf_counter()-start)
    print("100k ordered rows, seconds",elapsed,"median",median(elapsed))
    cache = Cache(root)
    waits = []
    with acquire(root):
        for _ in range(100):
            start = perf_counter()
            try:
                cache.manage(lambda: None)
            except GeoError as error:
                assert "busy" in str(error)
                waits.append((perf_counter()-start)*1000)
    assert len(waits) == 100
    print("100 contended main-thread acquisitions, ms median",median(waits),"max",max(waits))
