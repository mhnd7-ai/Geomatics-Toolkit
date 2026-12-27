"""Packaged 4C.3-D smoke and pixel tests. All counts are synthetic."""

import json
import os
from pathlib import Path
from shutil import copyfile

from qgis.core import (
    QgsGeometry,
    QgsRectangle,
    QgsProcessingContext,
    QgsProcessingFeedback,
)
from qgis.PyQt.QtGui import QImage, QColor
from survey_tools.globe_data import record
from survey_tools.globe_prepare import prepare
from survey_tools.geo_store import GeoError
from survey_tools.thematic_render import render
from survey_tools.thematic_style_algorithm import ThematicStyle
from checks import check, options

BLUE = QColor("#2166ac").rgb()


def example(path, name):
    if os.environ.get("CIRCLE_GALLERY"):
        copyfile(path, Path(os.environ["CIRCLE_GALLERY"]) / (name + ".png"))


def span(image, x, y):
    return sum(image.pixel(i, y) == BLUE for i in range(x - 35, x + 36))


def test_circles(tmp):
    verify_overlap_grid()
    tmp.mkdir()
    cache, opts = options(tmp)
    cache.offline = True
    rows = [
        record(
            QgsGeometry.fromRect(QgsRectangle(0, 0, 10, 6)),
            "local",
            "TEST",
            1,
            "v",
            "1",
            "Test",
        )
    ]
    coords = [(1, 4), (3, 4), (5, 4), (7, 4), (9, 4), (4, 2), (4.23, 2), (4.46, 2)]
    values = dict(
        first=[1, 1000000, 4000000, 0, None, 9000000, 9000000, 9000000],
        second=[1, 1000000, 4000000, 0, None, 100, 200, 300],
        bad=[1, 0, -1, 2, 3, 4, 5, 6],
    )
    src = tmp / "counts.geojson"
    src.write_text(
        json.dumps(
            dict(
                type="FeatureCollection",
                features=[
                    dict(
                        type="Feature",
                        properties={k: v[i] for k, v in values.items()},
                        geometry=dict(type="Point", coordinates=xy),
                    )
                    for i, xy in enumerate(coords)
                ],
            )
        )
    )
    prepare(
        cache,
        check,
        check,
        rows,
        dict(opts, source="local", input=str(src)),
        tmp / "points",
    )
    path = tmp / "points/features/data.gpkg"
    original = path.read_bytes()
    algorithm = ThematicStyle()
    algorithm.initAlgorithm()
    for name, field, config in (
        ("exact", "first", {}),
        ("shared-a", "first", dict(REFERENCE_MAX=9000000, MIN_DIAMETER=2)),
        ("shared-b", "second", dict(REFERENCE_MAX=9000000, MIN_DIAMETER=2)),
    ):
        dest = tmp / name
        args = dict(
            SOURCE=str(path),
            FIELD=field,
            OUTPUT=str(dest),
            PROPORTIONAL=True,
            SIZE=12,
            **config,
        )
        feedback = QgsProcessingFeedback()
        algorithm.processAlgorithm(args, QgsProcessingContext(), feedback)
        report = json.loads((dest / "map.json").read_bytes())
        legend = json.loads((dest / "legend.json").read_bytes())
        assert report["scale"]["mode"] == ("shared" if config else "automatic")
        assert report["scale"]["observed_maximum"] == max(filter(None, values[field]))
        assert report["scale"]["maximum"] == 9000000
        assert [r["count"] for r in legend] == [6, 1, 1]
        assert legend == report["legend"] and "legend.png" in report["hashes"]
        small = 4 if field == "second" else 1
        assert report["visibility"] == dict(
            overlapping=3 if field == "first" else 0,
            subpixel_before=small,
            adjusted=small if config else 0,
            subpixel_after=0 if config else small,
        ), report
        assert any("Overlapping" in s for s in report["warnings"]) == (field == "first")
        assert any("Enlarged" in s for s in report["warnings"]) == bool(config)
        img = QImage(str(dest / "preview.png"))
        key = QImage(str(dest / "legend.png"))
        widths = [span(img, round(700 + (x - 5) * 1400 / 11), 373) for x in (1, 3, 5)]
        samples = [span(key, 52, 92 + 76 * i) for i in range(3)]
        assert [s["diameter_mm"] for s in legend[0]["samples"]] == [4, 8, 12]
        for w, mm in zip(samples, (4, 8, 12)):
            assert abs(w - mm * 120 / 25.4) < 2, samples
        assert all(abs(a - b) <= 2 for a, b in zip(widths[1:], samples)), widths
        assert abs(widths[0] - (2 * 120 / 25.4 if config else 0)) < 2
        for i in (1, 2):
            ink = QColor(legend[i]["color"]).rgb()
            assert key.pixel(52, 92 + 76 * (i + 2)) == ink
            assert img.pixel(round(700 + 2 * i * 1400 / 11), 373) == ink
        example(dest / "preview.png", name)
        example(dest / "legend.png", "legend")
        print("4C.3-D", name, report["visibility"], widths, samples, flush=True)
    # Same anchors with a smaller maximum diameter no longer intersect.
    reduced = render(path, tmp / "smaller", "first", size=5, proportional=True)
    assert reduced["visibility"]["overlapping"] == 0
    for config in (
        dict(reference_maximum=0),
        dict(reference_maximum=-1),
        dict(reference_maximum=8999999),
        dict(reference_maximum=float("nan")),
        dict(reference_maximum=float("inf")),
        dict(minimum_mm=13),
        dict(minimum_mm=-1),
        dict(field="bad"),
    ):
        try:
            render(
                path,
                tmp / "invalid",
                config.pop("field", "first"),
                size=12,
                proportional=True,
                **config,
            )
        except GeoError:
            assert not (tmp / "invalid").exists()
        else:
            raise AssertionError(config)

    complete = set(tmp.glob("*/legend.png"))

    def cancel():
        if set(tmp.glob("*/legend.png")) - complete:
            raise GeoError("Cancel after legend")

    before = (tmp / "exact/map.json").read_bytes()
    for folder, callback in (("exact", check), ("cancel", cancel)):
        try:
            render(path, tmp / folder, "first", proportional=True, check=callback)
        except GeoError as error:
            if folder == "cancel":
                assert str(error) == "Cancel after legend"
            assert not (tmp / "cancel").exists()
        else:
            raise AssertionError(folder)
    assert (
        tmp / "exact/map.json"
    ).read_bytes() == before and path.read_bytes() == original


def verify_overlap_grid():
    """Independent all-pairs oracle for the grid's early exits and boundaries."""
    from collections import defaultdict
    import math
    import random
    from survey_tools.circle_preview import _overlaps
    rng = random.Random(45)
    for spread in (2, 50, 500):
        points = [(rng.uniform(-spread, spread), rng.uniform(-spread, spread),
                   rng.uniform(.01, 5)) for _ in range(240)]
        points.extend([(1000, 0, 5), (1010, 0, 5), (2000, 0, 1), (2000, 0, 1)])
        expected = sum(any(i != j and math.dist((x, y), (a, b)) < r + s
                           for j, (a, b, s) in enumerate(points))
                       for i, (x, y, r) in enumerate(points))
        for order in (points, list(reversed(points))):
            grid = defaultdict(list)
            for x, y, r in order:
                grid[math.floor(x/10), math.floor(y/10)].append((x, y, r))
            assert _overlaps(grid, check) == expected
    # Trigger the indexed path in two adjacent crowded cells. Include a
    # cross-cell overlap, exact tangency and a coincident pair.
    points = [(i / 128, 0, .00001) for i in range(256)]
    points.extend([(.9999, .5, .001), (1.0001, .5, .001),
                   (.25, .75, .125), (.50, .75, .125),
                   (.1, .2, .0001), (.1, .2, .0001)])
    grid = defaultdict(list)
    for x, y, r in points:
        grid[math.floor(x), math.floor(y)].append((x, y, r))
    assert _overlaps(grid, check) == 4
    assert _overlaps({(0, 0): [(i / 4096, 0, 1e-6) for i in range(4096)]}, check) == 0
    print("4C.3-F overlap grid matches all-pairs reference", flush=True)
