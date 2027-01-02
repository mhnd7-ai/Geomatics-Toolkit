"""Generate display-only Natural Earth label points and simplified land, public domain."""

import hashlib
import json
import sys
from pathlib import Path

from osgeo import ogr

from survey_tools.coverage_world import COUNTRIES


def features(folder, file, digest):
    path = Path(folder, file + ".zip").resolve()
    assert hashlib.sha256(path.read_bytes()).hexdigest() == digest
    ds = ogr.Open("/vsizip/" + str(path))
    yield from ds.GetLayer()


def generate(folder):
    points = {}
    for f in features(
        folder,
        "world",
        "5fed433373581fa648920435f937d95f2d3c0200e067409c6478dcdf1b853139",
    ):
        iso = {"SDS": "SSD", "PSX": "PSE"}.get(f["ADM0_A3"], f["ADM0_A3"])
        if iso in COUNTRIES:
            assert iso not in points
            points[iso] = [f["LABEL_X"], f["LABEL_Y"], f["NAME_AR"] or iso]
    assert sorted(points) == COUNTRIES
    land = []
    for f in features(
        folder,
        "land",
        "1926c621afd6ac67c3f36639bb1236134a48d82226dc675d3e3df53d02d2a3de",
    ):
        g = f.GetGeometryRef().SimplifyPreserveTopology(0.55)
        for ring in g:
            land.append(
                "M"
                + " ".join(
                    f"{round(3 * (180 + x))},{round(3 * (90 - y))}"
                    for x, y, *_ in ring.GetPoints()
                )
                + "Z"
            )
    print('"""Natural Earth 50m label coordinates and 110m land. Display only."""')
    print("POINTS =", json.dumps(points, sort_keys=True, ensure_ascii=False, indent=4))
    print("LAND =", repr("".join(land)))


if __name__ == "__main__":
    generate(sys.argv[1])
