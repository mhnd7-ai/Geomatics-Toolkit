"""Never give labels or cell coordinates to the detector. Score after extraction."""

import hashlib
import json
import resource
import sys
import time
from collections import Counter
from pathlib import Path

from survey_tools.hospital_extract import extract_file


def detect(path, iso, source, language, mode, manual=None):
    events = []
    start = time.monotonic()
    if mode == "registered":
        from measure_r72 import processing

        version, records = processing(path, iso, source, (), language, "discover")
        events.append({"event": "registered", "version": version})
    else:
        records = list(
            extract_file(
                path,
                iso3=iso,
                source=source,
                language=language,
                ocr=mode,
                pages=manual,
                diagnostic=events.append,
            )
        )
    elapsed = time.monotonic() - start
    assert all(row["review"] == "required" for row in records)
    pages = [e for e in events if e["event"] == "page"]
    return {
        "seconds": round(elapsed, 3),
        "rss_kib": resource.getrusage(0).ru_maxrss,
        "child_kib": resource.getrusage(-1).ru_maxrss,
        "pages_checked": len(pages) if mode != "registered" else None,
        "sources": dict(Counter(r["method"] for r in records)),
        "pages_with_records": sorted({r["page"] for r in records}),
        "inventory": events[-1],
        "rows": records,
    }


def evaluate(doc, mode):
    path = root / doc["file"]
    assert hashlib.sha256(path.read_bytes()).hexdigest() == doc["sha256"]
    run = detect(
        path,
        doc["iso"],
        doc["url"],
        doc["lang"],
        mode,
        [doc["page"]] if mode == "vision" else None,
    )
    rows = run.pop("rows")
    slots = [[] for _ in doc["windows"]]
    outside = 0
    for r in rows:
        l, t, b, d = r["cell_box"]
        x, y = (l + b) / 2, (t + d) / 2
        if r["page"] == doc["page"]:
            for group, (left, top, right, bottom) in zip(slots, doc["windows"]):
                if left <= x <= right and top <= y <= bottom:
                    group.append(r)
                    break
            else:
                outside += 1
    tp = dated = fp = 0
    detail = []
    for group, ref, years in zip(
        slots,
        [doc["reference"]] if len(slots) == 1 else [[r] for r in doc["reference"]],
        [doc["years"]] if len(slots) == 1 else [[y] for y in doc["years"]],
    ):
        group.sort(
            key=lambda r: (
                r["cell_box"][1] if doc.get("rotate_ccw") else r["cell_box"][0]
            )
        )
        ok = 0
        for i, r in enumerate(group):
            match = len(group) == len(ref) and r["value"] == ref[i]
            ok += match
            dated += match and r["year"] == years[i] and years[i] is not None
            detail.append(
                {
                    k: r[k]
                    for k in (
                        "value",
                        "year",
                        "calendar",
                        "raw_year",
                        "header",
                        "ownership",
                        "method",
                        "rule",
                        "cell_box",
                        "table_box",
                        "area",
                    )
                }
            )
        tp += ok
        fp += len(group) - ok
    return dict(
        mode=mode,
        iso=doc["iso"],
        file=doc["file"],
        tp=tp,
        fp=fp,
        fn=len(doc["reference"]) - tp,
        correct_with_year=dated,
        unlabelled_same_page=outside,
        other_pages=sum(r["page"] != doc["page"] for r in rows),
        matches=detail,
        **run,
    )


if __name__ == "__main__":
    root, manifest, out = map(Path, sys.argv[1:4])
    mode = sys.argv[4]
    for i, doc in enumerate(json.loads(manifest.read_text())):
        if len(sys.argv) > 5 and str(i) not in sys.argv[5:]:
            continue
        item = evaluate(doc, mode)
        print(
            mode,
            i,
            item["tp"],
            item["fp"],
            item["fn"],
            item["correct_with_year"],
            item["pages_checked"],
            item["seconds"],
            flush=True,
        )
        (out / f"{mode}{i}.json").write_text(
            json.dumps(item, indent=2, ensure_ascii=False) + "\n"
        )
