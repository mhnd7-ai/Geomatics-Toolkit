"""Run on pinned official PDFs locally. No downloads, training or native-text fallback."""

import hashlib
import json
import resource
import subprocess
import sys
import time
from pathlib import Path
from unittest.mock import patch

from survey_tools.hospital_extract import extract_file
from survey_tools.ocr_windows import dimensions, read_windows


def assess(doc, inputs, mode):
    path = inputs / doc["file"]
    if hashlib.sha256(path.read_bytes()).hexdigest() != doc["sha256"]:
        raise ValueError("Unrecognized source edition")
    calls = []
    original = subprocess.run

    def trace(args, *a, **kw):
        assert args[0] != "pdftotext"
        if args[0] == "tesseract":
            calls.append(args[args.index("--psm") + 1])
        return original(args, *a, **kw)

    begin = time.monotonic()
    page = doc["page"]
    events = []
    with patch.object(subprocess, "run", trace):
        if mode == "assisted":
            readings, events = read_windows(
                path,
                page,
                doc["windows"],
                doc["lang"],
                rotate_ccw=doc.get("rotate_ccw", False),
            )
            slots = [row["values"] for row in readings]
            outside = 0
        else:
            try:
                rows = list(
                    extract_file(
                        path,
                        iso3=doc["iso"],
                        source=doc["url"],
                        language=doc["lang"],
                        pages=[page],
                        ocr="cached",
                        diagnostic=events.append,
                    )
                )
            except ValueError as error:
                if "no hospital candidates" not in str(error):
                    raise
                rows = []
            assert all(
                row["method"].startswith("ocr-") and row["review"] == "required"
                for row in rows
            )
            readings = [
                {k: r[k] for k in ("value", "header", "area", "ocr")} for r in rows
            ]
            w, h = dimensions(path, page)
            outside = 0
            groups = [[] for _ in doc["windows"]]
            for row in rows:
                bbox = row["ocr"]["bbox"]
                if bbox:
                    scale = int(row["ocr"]["dpi"] * 8.27) / max(w, h)
                    x = (bbox["x"] + bbox["width"] / 2) * 10000 / (w * scale)
                    y = (bbox["y"] + bbox["height"] / 2) * 10000 / (h * scale)
                    for idx, (l, t, r, b) in enumerate(doc["windows"]):
                        if l <= x <= r and t <= y <= b:
                            groups[idx].append(
                                (-y if doc.get("rotate_ccw") else x, row["value"])
                            )
                            break
                    else:
                        outside += 1
                else:
                    outside += 1
            slots = [[v for _, v in sorted(g, key=lambda e: e[0])] for g in groups]
    # All scoring happens after selection. An ambiguous width gets no alignment credit.
    reference = doc["reference"]
    if len(slots) == 1:
        labels = [reference]
    else:
        labels = [[n] for n in reference]
    assert len(labels) == len(slots)
    tp = sum(
        a == b
        for group, values in zip(labels, slots)
        if len(group) == len(values)
        for a, b in zip(group, values)
    )
    return {
        "iso": doc["iso"],
        "mode": mode,
        "file": doc["file"],
        "tp": tp,
        "fp": sum(map(len, slots)) - tp,
        "fn": len(reference) - tp,
        "outside": outside,
        "seconds": round(time.monotonic() - begin, 3),
        "rss_kib": resource.getrusage(0).ru_maxrss,
        "child_kib": resource.getrusage(-1).ru_maxrss,
        "calls": len(calls),
        "events": events,
        "review_required": True,
        "readings": readings,
    }


def metrics(rows):
    tp, fp, fn = (sum(row[key] for row in rows) for key in ("tp", "fp", "fn"))
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": tp / (tp + fp) if tp + fp else None,
        "recall": tp / (tp + fn),
        "f1": 2 * tp / (2 * tp + fp + fn),
        "seconds": round(sum(row["seconds"] for row in rows), 3),
        "rss_kib": max(r["rss_kib"] for r in rows),
        "child_kib": max(r["child_kib"] for r in rows),
        "outside": sum(r["outside"] for r in rows),
        "calls": sum(r["calls"] for r in rows),
    }


if __name__ == "__main__":
    root = Path(sys.argv[1])
    manifest = Path(sys.argv[2])
    docs = json.loads(manifest.read_text())
    if len(sys.argv) > 3:
        print(json.dumps(assess(docs[int(sys.argv[3])], root, sys.argv[4])))
    else:
        result = {}
        for mode in ("full", "assisted"):
            rows = []
            for i, doc in enumerate(docs):
                line = subprocess.check_output(
                    [sys.executable, __file__, str(root), str(manifest), str(i), mode],
                    timeout=900,
                )
                item = json.loads(line)
                item.update(metrics([item]))
                print(
                    mode, item["file"], item["tp"], item["fp"], item["fn"], flush=True
                )
                rows.append(item)
            scores = {
                code: metrics([r for r in rows if code in (r["iso"], "ALL")])
                for code in sorted({r["iso"] for r in rows} | {"ALL"})
            }
            result[mode] = {
                "scores": scores,
                "documents": rows,
                "additional_pair": metrics(rows[7:]),
            }
        (manifest.parent / "international.json").write_text(
            json.dumps(result, indent=2, ensure_ascii=False) + "\n"
        )
