"""Generate synthetic results and verify all cells independently."""

from pathlib import Path
from tempfile import TemporaryDirectory
from time import process_time, perf_counter
import resource
import sys
import gc

sys.path.insert(0, ".")
from survey_tools.excel import workbook
from zipfile import ZipFile

n = int(sys.argv[1])
with TemporaryDirectory() as tmp:
    path = Path(tmp) / "survey.xlsx"
    start = perf_counter()
    cpu = process_time()
    with workbook(path, ["id", "x", "y", "z"]) as add:
        for i in range(n):
            add([f"{i:08}", i, -i, i + 0.25])
    elapsed = perf_counter() - start
    cpu = process_time() - cpu
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    gc.collect()
    rss = Path("/proc/self/status").read_text().split("VmRSS:")[1].split()[0]
    total = 0
    with ZipFile(path) as archive:
        for key in archive.namelist():
            if key.startswith("xl/worksheets/") and not key.endswith("/sheet1.xml"):
                import xml.parsers.expat

                parser = xml.parsers.expat.ParserCreate()
                values = []

                def end(tag):
                    global total
                    if tag == "row":
                        if values[0] != "id":
                            assert values == [
                                f"{total:08}",
                                str(total),
                                str(-total),
                                str(total + 0.25),
                            ]
                            total += 1
                        values.clear()

                parser.buffer_text = True
                parser.StartElementHandler = lambda tag, attrs: None
                parser.CharacterDataHandler = values.append
                parser.EndElementHandler = end
                with archive.open(key) as stream:
                    parser.ParseFile(stream)
    assert total == n
    print(n, round(elapsed, 3), round(cpu, 3), peak, rss, total)
