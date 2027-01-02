"""Optional isolated CPU inference. This module never imports QGIS or receives a PDF."""

import hashlib
import itertools
import json
import re
import sys
import time
from importlib import metadata
from pathlib import Path

WEIGHTS = {
    "rapid_table/models/slanet-plus.onnx": "d57a942af6a2f57d6a4a0372573c696a2379bf5857c45e2ac69993f3b334514b",
    "rapidocr_onnxruntime/models/ch_ppocr_mobile_v2.0_cls_infer.onnx": "e47acedf663230f8863ff1ab0e64dd2d82b838fceb5957146dab185a89d6215c",
    "rapidocr_onnxruntime/models/ch_PP-OCRv4_rec_infer.onnx": "48fc40f24f6d2a207a2b1091d3437eb3cc3eb6b676dc3ef9c37384005483683b",
    "rapidocr_onnxruntime/models/ch_PP-OCRv4_det_infer.onnx": "d2a7720d45a54257208b1e13e36a8479894cb74155a5efe29462512d42f49da9",
}


def verify():
    paths = {}
    for file, digest in WEIGHTS.items():
        package = file.split("/")[0]
        path = Path(metadata.distribution(package).locate_file(file))
        if (
            path.stat().st_size > 32000000
            or hashlib.sha256(path.read_bytes()).hexdigest() != digest
        ):
            raise ValueError("Unrecognized model " + file)
        paths[file.split("/")[-1]] = str(path)
    return paths


def grid(tokens, boxes):
    # Keep merged spans and the predicted header band. Never create numeric values.
    used = set()
    row = -1
    header = False
    index = 0
    for tag in re.findall(r"<(?:thead|/thead|tr|td)\b[^>]*>", "".join(tokens)):
        if tag.startswith("<tr"):
            row += 1
            col = 0
        elif tag.startswith("<td") and row >= 0 and index < len(boxes):
            while (row, col) in used:
                col += 1
            spans = dict(re.findall(r'(rowspan|colspan)="(\d+)"', tag))
            h, w = [
                min(64, max(1, int(spans.get(t, 1)))) for t in ("rowspan", "colspan")
            ]
            for i in range(h):
                used.update((row + i, col + j) for j in range(w))
            yield [row, col, h, w, header, boxes[index]]
            col += w
            index += 1
        else:
            header = tag == "<thead>"


def main():
    start = time.monotonic()
    if sys.platform.startswith("linux"):
        import resource

        cap = 3 * 1024**3
        old = resource.getrlimit(resource.RLIMIT_AS)
        resource.setrlimit(
            resource.RLIMIT_AS, (min(cap, old[0]) if old[0] >= 0 else cap, old[1])
        )
    paths = verify()
    import cv2
    import numpy as np
    import rapid_table
    from rapid_table.table_structure import TableStructurer
    from rapidocr_onnxruntime import RapidOCR

    cv2.setNumThreads(1)
    threads = {"intra_op_num_threads": 1, "inter_op_num_threads": 1}
    structure = TableStructurer(
        {"model_path": paths["slanet-plus.onnx"], "use_cuda": False, **threads}
    )
    engine = RapidOCR(
        **threads,
        det_limit_type="max",
        det_limit_side_len=1856,
        max_side_len=3500,
        **{
            k + "_model_path": next(
                p for name, p in paths.items() if "_" + k + "_" in name
            )
            for k in ("cls", "rec", "det")
        },
    )
    info = {
        "versions": {
            name: metadata.version(name)
            for name in ("rapid-table", "rapidocr-onnxruntime", "onnxruntime")
        },
        "opencv": cv2.__version__,
        "models": WEIGHTS,
        "model_bytes": sum(Path(p).stat().st_size for p in paths.values()),
        "startup": time.monotonic() - start,
    }
    print(json.dumps(info), flush=True)
    for line in sys.stdin:
        start = time.monotonic()
        turns = int(line)
        a = cv2.imread("page.pgm", 0)
        if a is None or a.size > 12000000 or turns not in range(4):
            raise ValueError("Invalid raster")
        a = np.ascontiguousarray(np.rot90(a, turns))
        height, width = a.shape
        # Locate separate page panels using persistent vertical whitespace.
        breaks = [0]
        if width > 2 * height:
            quiet = (a < 110).mean(axis=0) < 0.007
            edges = np.flatnonzero(np.diff(np.r_[False, quiet, False])).reshape(-1, 2)
            for l, r in edges:
                x = int((l + r) // 2)
                if (
                    r - l >= width * 0.006
                    and x - breaks[-1] > width * 0.105
                    and width - x > width * 0.105
                ):
                    breaks.append(x)
        breaks.append(width)
        for size in [(max(60, width // 30), 1), (1, max(60, height // 24))]:
            mask = cv2.morphologyEx(
                (a < 140).astype("uint8"),
                cv2.MORPH_OPEN,
                cv2.getStructuringElement(cv2.MORPH_RECT, size),
            )
            a[cv2.dilate(mask, np.ones((3, 3), np.uint8)) > 0] = 255
        cv2.imwrite("clean.png", a)
        bands = []
        dark = (a < 190).mean(axis=1) > 0.38
        for l, r in np.flatnonzero(np.diff(np.r_[False, dark, False])).reshape(-1, 2):
            if not 20 < r - l < height * 0.09 or len(bands) >= 5:
                continue
            band = a[l:r]
            xs = np.where((band < 185).mean(axis=0) > 0.5)[0]
            if not len(xs):
                continue
            inverted = np.where(band > 200, 0, 255).astype("uint8")
            inverted[:, : min(xs)] = 255
            inverted[:, max(xs) + 1 :] = 255
            cv2.imwrite(
                f"band{len(bands)}.png",
                cv2.copyMakeBorder(inverted, 16, 16, 0, 0, 0, value=255),
            )
            bands.append(int(l) - 16)

        def rect(points):
            xy = np.array(points).reshape(-1, 2)
            return [round(float(x), 2) for x in (*xy.min(0), *xy.max(0))]

        panels = []
        for left, right in itertools.pairwise(breaks):
            img = cv2.cvtColor(a[:, left:right], cv2.COLOR_GRAY2BGR)
            tokens, cells, _ = structure(img)
            cells = rapid_table.RapidTable.adapt_slanet_plus(None, img, cells)
            cells[:, 0::2] += left
            rows, _ = engine(img)
            words = [
                [text, score, rect(np.array(pts) + [left, 0])]
                for pts, text, score in (rows or [])
            ]
            panels.append(
                {
                    "x": [left, right],
                    "words": words,
                    "cells": list(grid(tokens, list(map(rect, cells)))),
                }
            )
        print(
            json.dumps(
                {
                    "bands": bands,
                    "size": [width, height],
                    "panels": panels,
                    "seconds": time.monotonic() - start,
                },
                allow_nan=False,
            ),
            flush=True,
        )


if __name__ == "__main__":
    main()
