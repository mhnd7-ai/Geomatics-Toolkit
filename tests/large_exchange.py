"""Measure complete exports on generated data. Timing is informational."""
import csv
import sys
import tempfile
from pathlib import Path
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from field_exchange import audit_gga_statuses, export_control
from survey_points import write_cad_points


def run(directory):
    count = 100_000
    source = directory / "survey.csv"
    with source.open("w") as stream:
        stream.write("point_number,easting,northing,elevation\n")
        for number in range(1, count + 1):
            stream.write(f"{number},{number},2000,-1\n")
    for name, export, last in [
        ("xyz", lambda p: write_cad_points(source, p, "autocad"), [100000, 2000, -1]),
        ("control", lambda p: export_control(source, p), [100000, 100000, 2000, -1]),
    ]:
        target = directory / name
        start = perf_counter()
        assert export(target) == count
        elapsed = perf_counter() - start
        with target.open(newline="") as stream:
            reader = csv.reader(stream)
            for index in range(1, count + 1):
                expected = [index, *last[1:]] if name == "xyz" else [index, index, *last[2:]]
                assert list(map(float, next(reader))) == expected
            assert next(reader, None) is None
        print(f"{name}: {count} rows, {elapsed:.3f} s, {target.stat().st_size} bytes")

    source = directory / "receiver.nmea"
    sample = (ROOT / "examples/gnss_quality.nmea").read_bytes().rstrip() + b"\n"
    source.write_bytes(sample * 50_000)
    start = perf_counter()
    counts = audit_gga_statuses(source, directory / "audit.csv")
    assert counts == {"rtk_fixed": 50000, "rtk_float": 50000, "no_fix": 50000}
    print(f"GGA: {sum(counts.values())} rows, {perf_counter()-start:.3f} s, {dict(counts)}")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        run(Path(folder))
